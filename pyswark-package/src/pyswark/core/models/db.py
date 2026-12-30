"""A catalog of named records backed by SQLite."""

from __future__ import annotations

import enum as _enum
import os
import sqlite3
import threading
import uuid
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, ClassVar, Self

from pydantic import Field, PrivateAttr, model_validator
from sqlalchemy import func, or_, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from pyswark.core import _compat
from pyswark.core.models.body import Body, BodySQLModel
from pyswark.core.models.info import Info, InfoSQLModel, to_utc
from pyswark.core.models.mixin import TypeCheck
from pyswark.core.models.record import Record, RecordSQLModel
from pyswark.core.models.record_filter import RecordFilter
from pyswark.core.models.uri import Uri
from pyswark.lib import enum
from pyswark.lib.locate import locate
from pyswark.lib.pydantic import base, ser_des

type Name = str | _enum.Enum
type PathLike = str | os.PathLike[str]

_LEGACY_FIELDS = frozenset({"url", "datahandler", "persist"})
_SQLITE_HEADER = b"SQLite format 3\x00"
_META_TABLE = "_pyswark_catalog_meta"
_SIDECARS = ("-wal", "-shm", "-journal")


class CatalogError(Exception):
    """Base class for catalog errors."""


class DuplicateRecordError(CatalogError):
    """A record with this name already exists."""


class InvalidCatalogError(CatalogError, ValueError):
    """The file is not a SQLite catalog."""


class Page(list[Record]):
    """One page of query results. ``total`` counts every matching record."""

    total: int

    def __init__(self, records: Iterable[Record] = (), total: int = 0):
        super().__init__(records)
        self.total = total


def _name(name: Name | None) -> str | None:
    return name.name if isinstance(name, _enum.Enum) else name


def _naive(value: datetime) -> datetime:
    return value.replace(tzinfo=None)


# -- files --------------------------------------------------------------------

def _check_file(path: Path) -> None:
    if path.is_dir():
        raise InvalidCatalogError(f"{path} is a directory")
    if path.exists():
        with path.open("rb") as fp:
            header = fp.read(len(_SQLITE_HEADER))
        if header and header != _SQLITE_HEADER:
            raise InvalidCatalogError(f"{path} is not a SQLite catalog")


def _remove_files(path: Path, suffixes: Iterable[str] = ("", *_SIDECARS)) -> None:
    for suffix in suffixes:
        Path(f"{path}{suffix}").unlink(missing_ok=True)


def _stored_class(path: Path) -> type[Db] | None:
    """Return the catalog class recorded in *path*, if it can be loaded."""
    try:
        with closing(sqlite3.connect(path)) as conn:
            row = conn.execute(f"SELECT model_uri FROM {_META_TABLE} WHERE id=1").fetchone()
    except sqlite3.Error:
        return None
    if not row or not row[0]:
        return None
    try:
        cls = locate(row[0])
    except LookupError:
        return None
    return cls if isinstance(cls, type) and issubclass(cls, Db) else None


# -- storage ------------------------------------------------------------------

_ORDER = {
    "id": RecordSQLModel.id,
    "name": InfoSQLModel.name,
    "model": BodySQLModel.model,
    "created": InfoSQLModel.date_created,
    "modified": InfoSQLModel.date_modified,
}


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _like(pattern: str):
    return InfoSQLModel.name.like(pattern, escape="\\")


def _group(group: str):
    return or_(InfoSQLModel.name == group, _like(f"{_escape(group)}-%"))


def _conditions(where: RecordFilter) -> list:
    created, modified = InfoSQLModel.date_created, InfoSQLModel.date_modified
    build = {
        "name": lambda v: InfoSQLModel.name == v,
        "name_prefix": lambda v: _like(f"{_escape(v)}%"),
        "name_contains": lambda v: _like(f"%{_escape(v)}%"),
        "group": _group,
        "model": lambda v: BodySQLModel.model == v,
        "created_after": lambda v: created >= _naive(v),
        "created_before": lambda v: created < _naive(v),
        "modified_after": lambda v: modified >= _naive(v),
        "modified_before": lambda v: modified < _naive(v),
    }
    return [build[key](value) for key, value in where if value is not None]


def _joined(statement):
    return (
        statement.select_from(RecordSQLModel)
        .join(InfoSQLModel, RecordSQLModel.info_id == InfoSQLModel.id)
        .join(BodySQLModel, RecordSQLModel.body_id == BodySQLModel.id)
    )


def _rows():
    return select(RecordSQLModel).options(
        selectinload(RecordSQLModel.info), selectinload(RecordSQLModel.body)
    )


def _find(session: Session, name: str) -> RecordSQLModel | None:
    return session.exec(_joined(_rows()).where(InfoSQLModel.name == name)).first()


class _Store:
    """Private SQLite storage behind :class:`Db`."""

    def __init__(self, url: str):
        self.engine = create_engine(
            url, connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        SQLModel.metadata.create_all(self.engine)
        if ":memory:" not in url:
            with self.engine.connect() as conn:
                conn.execute(text("PRAGMA journal_mode=WAL"))
                conn.execute(text("PRAGMA busy_timeout=5000"))
                conn.commit()
        # StaticPool shares one connection, so threads must take turns.
        self._lock = threading.RLock()
        self._session: Session | None = None

    def close(self) -> None:
        self.engine.dispose(close=True)

    @contextmanager
    def transaction(self, commit: bool = True) -> Iterator[Session]:
        with self._lock:
            if self._session is not None:
                yield self._session
                return
            with Session(self.engine) as session:
                self._session = session
                try:
                    yield session
                    if commit:
                        session.commit()
                except BaseException:
                    session.rollback()
                    raise
                finally:
                    self._session = None

    def insert(self, records: Sequence[Record]) -> list[Record]:
        with self.transaction() as session:
            rows = []
            for record in records:
                row = record.asSQLModel()
                session.add(row)
                try:
                    session.flush()
                except IntegrityError as exc:
                    raise DuplicateRecordError(
                        f"a record named {record.info.name!r} already exists"
                    ) from exc
                rows.append(row)
            return [row.asModel() for row in rows]

    def upsert(self, records: Sequence[Record]) -> list[Record]:
        with self.transaction() as session:
            rows = []
            for record in records:
                row = _find(session, record.info.name)
                if row is None:
                    row = record.asSQLModel()
                    session.add(row)
                else:
                    row.body.model = record.body.model
                    row.body.contents = record.body.contents
                    row.body.version = record.body.version
                    now = _naive(datetime.now(timezone.utc))
                    previous = row.info.date_modified
                    if previous is not None and now <= previous:
                        now = previous + timedelta(microseconds=1)
                    row.info.date_modified = now
                session.flush()
                rows.append(row)
            return [row.asModel() for row in rows]

    def get(self, name: str) -> Record | None:
        with self.transaction(commit=False) as session:
            row = _find(session, name)
            return row.asModel() if row is not None else None

    def contains(self, name: str) -> bool:
        with self.transaction(commit=False) as session:
            found = session.exec(select(InfoSQLModel.id).where(InfoSQLModel.name == name))
            return found.first() is not None

    def delete(self, name: str) -> bool:
        with self.transaction() as session:
            row = _find(session, name)
            if row is None:
                return False
            session.delete(row.info)
            session.delete(row.body)
            session.delete(row)
            session.flush()
            return True

    def all(self) -> list[Record]:
        with self.transaction(commit=False) as session:
            return [row.asModel() for row in session.exec(_rows().order_by(RecordSQLModel.id))]

    def names(self, group: str | None) -> list[str]:
        statement = _joined(select(InfoSQLModel.name)).order_by(RecordSQLModel.id)
        if group is not None:
            statement = statement.where(_group(group))
        with self.transaction(commit=False) as session:
            return list(session.exec(statement))

    def query(self, where: RecordFilter, order_by: str, offset: int, limit: int | None) -> Page:
        key = order_by.removeprefix("-")
        if key not in _ORDER:
            raise ValueError(f"cannot order by {order_by!r}; choose from {', '.join(_ORDER)}")
        if offset < 0 or (limit is not None and limit < 0):
            raise ValueError("offset and limit must not be negative")
        direction = "desc" if order_by.startswith("-") else "asc"
        conditions = _conditions(where)
        statement = (
            _joined(_rows())
            .where(*conditions)
            .order_by(getattr(_ORDER[key], direction)(), getattr(RecordSQLModel.id, direction)())
            .offset(offset)
            .limit(limit)
        )
        with self.transaction(commit=False) as session:
            total = session.exec(_joined(select(func.count())).where(*conditions)).one()
            return Page((row.asModel() for row in session.exec(statement)), total)

    def set_class(self, model_uri: str) -> None:
        with self.transaction() as session:
            conn = session.connection()
            conn.execute(text(
                f"CREATE TABLE IF NOT EXISTS {_META_TABLE} "
                "(id INTEGER PRIMARY KEY, model_uri TEXT NOT NULL)"
            ))
            conn.execute(
                text(f"INSERT OR REPLACE INTO {_META_TABLE} (id, model_uri) VALUES (1, :uri)"),
                {"uri": model_uri},
            )

    def checkpoint(self) -> None:
        with self.engine.connect() as conn:
            conn.execute(text("PRAGMA wal_checkpoint(TRUNCATE)"))


# -- catalog ------------------------------------------------------------------

def _load_record(item: Any) -> Record:
    if isinstance(item, Record):
        return item
    if ser_des.isSerializedDict(item):
        return ser_des.fromDict(item)
    return Record.model_validate(item)


class Db(base.BaseModel):
    """A catalog of named records, held in memory or in a SQLite file.

    ``Db()`` creates an in-memory catalog and :meth:`open` opens a file.
    Subclasses restrict what can be stored with ``allowed_models`` and accept
    other inputs by overriding :meth:`_to_record`.
    """

    allowed_models: ClassVar[tuple[type, ...]] = ()
    """Model classes this catalog accepts. Empty accepts any model."""

    catalogPath: Path | None = Field(default=None, description="SQLite file, or None in memory")
    engine_url: str = Field(default="", description="SQLAlchemy URL override")

    _store: _Store | None = PrivateAttr(default=None)

    @model_validator(mode="wrap")
    @classmethod
    def _load(cls, data, handler):
        if not isinstance(data, dict):
            return handler(data)
        data = {k: v for k, v in data.items() if k not in _LEGACY_FIELDS}
        if data.get("catalogPath") == "":
            data["catalogPath"] = None
        seed = data.pop("records", None) or data.pop("seedRecords", None)
        data.pop("seedRecords", None)
        db = handler(data)
        if seed:
            db._storage().insert([db._checked(_load_record(item)) for item in seed])
        return db

    @classmethod
    def open(cls, path: PathLike) -> Self:
        """Open the catalog file at *path*, creating it when it is missing.

        Raises :class:`InvalidCatalogError` when the file is not SQLite.
        """
        path = Path(path)
        _check_file(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        db = cls(catalogPath=path)
        db._storage()
        return db

    @classmethod
    def open_saved(cls, path: PathLike, *, default: type[Db] | None = None) -> Db:
        """Open an existing catalog as the class that saved it.

        Files that do not record a class open as *default*, or as this class.
        """
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"catalog not found: {path}")
        _check_file(path)
        return (_stored_class(path) or default or cls).open(path)

    def save(self, path: PathLike) -> None:
        """Save a copy of this catalog to *path*, replacing any file there."""
        path = Path(path).resolve()
        model_uri = type(self).getModelUri()
        if self.catalogPath is not None and self.catalogPath.resolve() == path and path.exists():
            self._storage().set_class(model_uri)
            return

        staging = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
        copy = type(self).open(staging)
        try:
            store = copy._storage()
            store.insert(self.records)
            store.set_class(model_uri)
            store.checkpoint()
            copy.close()
            _remove_files(path, _SIDECARS)
            staging.replace(path)
        finally:
            copy.close()
            _remove_files(staging)

    def close(self) -> None:
        """Release the database connection."""
        if self._store is not None:
            self._store.close()
            self._store = None

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()

    def _storage(self) -> _Store:
        if self._store is None:
            url = self.engine_url or "sqlite:///:memory:"
            if not self.engine_url and self.catalogPath is not None:
                _check_file(self.catalogPath)
                url = f"sqlite:///{self.catalogPath.resolve()}"
            self._store = _Store(url)
        return self._store

    # -- extension point

    def _to_record(self, obj: Any, name: str | None) -> Record:
        """Turn *obj* into the record to store. Override to accept more types."""
        if isinstance(obj, Record):
            if name and name != obj.info.name:
                return Record(info=obj.info.clone(name=name), body=obj.body)
            return obj
        if isinstance(obj, base.BaseModel):
            if not name:
                raise ValueError(f"name is required for type={type(obj)}")
            body = obj if isinstance(obj, Body) else Body(model=obj)
            return Record(info=Info(name=name), body=body)
        raise TypeError(f"cannot store a value of type {type(obj).__name__} (name={name!r})")

    def _checked(self, record: Record) -> Record:
        if self.allowed_models:
            model = TypeCheck.importType(record.body.model)
            if not issubclass(model, tuple(self.allowed_models)):
                raise ValueError(f"type={model} is not an allowed subclass: {self.allowed_models}")
        return record

    def _record(self, obj: Any, name: Name | None = None) -> Record:
        return self._checked(self._to_record(obj, _name(name)))

    # -- writes

    def post(
        self, obj: Any, *, name: Name | None = None, created: datetime | str | None = None
    ) -> Record:
        """Add a new record. Raises :class:`DuplicateRecordError` if *name* is taken."""
        record = self._record(obj, name)
        if created is not None:
            stamp = to_utc(created)
            info = record.info.model_copy(update={"date_created": stamp, "date_modified": stamp})
            record = Record(info=info, body=record.body)
        return self._storage().insert([record])[0]

    def put(self, obj: Any, *, name: Name | None = None) -> Record:
        """Add a record or update the one with the same name.

        An update keeps the record's ``id`` and ``date_created`` and advances
        ``date_modified``.
        """
        return self._storage().upsert([self._record(obj, name)])[0]

    def post_many(self, records: Iterable[Any]) -> list[Record]:
        """Add every record in one transaction."""
        return self._storage().insert([self._record(r) for r in records])

    def put_many(self, records: Iterable[Any]) -> list[Record]:
        """Add or update every record in one transaction."""
        return self._storage().upsert([self._record(r) for r in records])

    def merge(self, other: Db) -> None:
        """Add or update every record from *other*."""
        if not isinstance(other, Db):
            raise TypeError(f"can only merge type Db, got type={type(other)}")
        self.put_many(other.records)

    def delete(self, name: Name) -> bool:
        """Delete a record and return whether it existed."""
        return self._storage().delete(_name(name))

    @contextmanager
    def transaction(self) -> Iterator[Self]:
        """Group writes so they all commit, or all roll back on an error."""
        with self._storage().transaction():
            yield self

    # -- reads

    def get(self, name: Name) -> Record | None:
        """Return the record called *name*, or ``None``."""
        return self._storage().get(_name(name))

    def __contains__(self, name: Name) -> bool:
        return self._storage().contains(_name(name))

    def names(self, *, group: str | None = None) -> list[str]:
        """Return record names in insertion order.

        *group* keeps the record named *group* and those starting with ``group-``.
        """
        return self._storage().names(group)

    def query(
        self,
        *,
        where: RecordFilter | Mapping[str, Any] | None = None,
        order_by: str = "id",
        offset: int = 0,
        limit: int | None = None,
    ) -> Page:
        """Return the records matching *where*.

        *order_by* is ``id``, ``name``, ``model``, ``created``, or ``modified``.
        Prefix it with ``-`` for descending order.
        """
        where = RecordFilter.model_validate(where if where is not None else {})
        return self._storage().query(where, order_by, offset, limit)

    @property
    def records(self) -> list[Record]:
        """Every record in insertion order."""
        if self._store is None and self.catalogPath is None and not self.engine_url:
            return []
        return self._storage().all()

    @property
    def enum(self):
        """An enum whose members are the record names."""
        return enum.Enum.createDynamically({n: n for n in self.names()})

    def to_memory(self) -> Self:
        """Return an in-memory copy, which serializes its records inline."""
        copy = type(self)()
        copy._storage().insert(self.records)
        return copy

    def model_dump(self, *args, **kwargs):
        """Include the records of an in-memory catalog."""
        data = super().model_dump(*args, **kwargs)
        if self.catalogPath is None and (rows := self.records):
            data["records"] = [ser_des.toDict(rec) for rec in rows]
        return data

    # -- deprecated names

    getByName = _compat.alias(get, "getByName")
    deleteByName = _compat.alias(delete, "deleteByName")
    getNames = _compat.alias(names, "getNames")
    dispose = _compat.alias(close, "dispose")
    materializeInMemory = _compat.alias(to_memory, "materializeInMemory")

    @classmethod
    def openCatalog(cls, path, **kw):
        """Deprecated alias of ``open``."""
        _compat.warn("openCatalog", "open")
        return cls.open(path)

    @classmethod
    def connect(cls, url, datahandler="", persist=False, **kw):
        """Deprecated alias of ``open``."""
        _compat.warn("connect", "open")
        if str(url).startswith("sqlite:"):
            return cls(engine_url=str(url))
        return cls.open(Uri.parse(url).path)

    def getAll(self):
        """Deprecated alias of ``records``."""
        _compat.warn("getAll", "records")
        return self.records

    def postAll(self, objs):
        """Deprecated alias of ``post_many``."""
        _compat.warn("postAll", "post_many")
        self.post_many(objs)
        return self

    def getNameList(self, group=None):
        """Deprecated. Use ``names``."""
        _compat.warn("getNameList", "names")
        return sorted(self.names(group=group))

    def latestNameInGroup(self, group):
        """Deprecated. Use ``query``."""
        _compat.warn("latestNameInGroup", "query")
        page = self.query(where=RecordFilter(group=group), order_by="-created", limit=1)
        return page[0].info.name if page else None
