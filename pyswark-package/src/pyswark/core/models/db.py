"""A catalog of named records backed by SQLite."""

from __future__ import annotations

import enum as _enum
import json
import os
import sqlite3
import threading
import uuid
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, ClassVar, Self

import sqlalchemy as sa
from pydantic import Field, PrivateAttr, model_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import StaticPool

from pyswark.core import _compat
from pyswark.core.models import _catalog_files as files
from pyswark.core.models import can_wrap, primitive, wrap
from pyswark.core.models.body import Body
from pyswark.core.models.info import Info, to_utc
from pyswark.core.models.mixin import TypeCheck
from pyswark.core.models.record import Record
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


class RecordNotFoundError(CatalogError, KeyError):
    """No record has this name."""

    def __str__(self) -> str:
        return str(self.args[0]) if self.args else ""


class ModelNotAllowedError(CatalogError, ValueError):
    """This catalog does not accept models of this class."""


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


def _duplicate(name: str) -> DuplicateRecordError:
    return DuplicateRecordError(f"a record named {name!r} already exists")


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


def _catalog_class(model_uri: Any) -> type[Db] | None:
    if not model_uri or not isinstance(model_uri, str):
        return None
    try:
        cls = locate(model_uri)
    except LookupError:
        return None
    return cls if isinstance(cls, type) and issubclass(cls, Db) else None


def _stored_class(path: Path) -> type[Db] | None:
    """Return the catalog class recorded in *path*, if it can be loaded."""
    try:
        with closing(sqlite3.connect(path)) as conn:
            row = conn.execute(f"SELECT model_uri FROM {_META_TABLE} WHERE id=1").fetchone()
    except sqlite3.Error:
        return None
    return _catalog_class(row[0]) if row else None


def _plain_round_trip(value: Any) -> Any:
    return json.loads(json.dumps(value))


# -- storage ------------------------------------------------------------------

# The table names come from the SQLModel classes that first created them.
_metadata = sa.MetaData()
_INFO = sa.Table(
    "infosqlmodel", _metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("name", sa.String, nullable=False, index=True, unique=True),
    sa.Column("date_created", sa.DateTime, nullable=False, index=True),
    sa.Column("date_modified", sa.DateTime, nullable=False, index=True),
)
_BODY = sa.Table(
    "bodysqlmodel", _metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("model", sa.String, nullable=False),
    sa.Column("contents", sa.String, nullable=False),
    sa.Column("version", sa.Integer),
)
_RECORD = sa.Table(
    "recordsqlmodel", _metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("info_id", sa.Integer, sa.ForeignKey("infosqlmodel.id")),
    sa.Column("body_id", sa.Integer, sa.ForeignKey("bodysqlmodel.id")),
)
_JOINED = _RECORD.join(_INFO, _RECORD.c.info_id == _INFO.c.id).join(
    _BODY, _RECORD.c.body_id == _BODY.c.id
)
_OUTER = _RECORD.outerjoin(_INFO, _RECORD.c.info_id == _INFO.c.id).outerjoin(
    _BODY, _RECORD.c.body_id == _BODY.c.id
)
_COLUMNS = (
    _RECORD.c.id, _RECORD.c.info_id, _RECORD.c.body_id,
    _INFO.c.id, _INFO.c.name, _INFO.c.date_created, _INFO.c.date_modified,
    _BODY.c.id, _BODY.c.model, _BODY.c.contents, _BODY.c.version,
)
_UPDATE_BODY = _BODY.update().where(_BODY.c.id == sa.bindparam("key")).values(
    model=sa.bindparam("model"),
    contents=sa.bindparam("contents"),
    version=sa.bindparam("version"),
)
_UPDATE_INFO = _INFO.update().where(_INFO.c.id == sa.bindparam("key")).values(
    date_modified=sa.bindparam("date_modified")
)
_LOCK_FOR_WRITE = sa.text("UPDATE recordsqlmodel SET id = id WHERE 0")
_CHUNK = 500  # keeps IN (...) lists under SQLite's variable limit

_ORDER = {
    "id": _RECORD.c.id,
    "name": _INFO.c.name,
    "model": _BODY.c.model,
    "created": _INFO.c.date_created,
    "modified": _INFO.c.date_modified,
}


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _like(pattern: str):
    return _INFO.c.name.like(pattern, escape="\\")


def _group(group: str):
    return sa.or_(_INFO.c.name == group, _like(f"{_escape(group)}-%"))


def _conditions(where: RecordFilter) -> list:
    created, modified = _INFO.c.date_created, _INFO.c.date_modified
    build = {
        "name": lambda v: _INFO.c.name == v,
        "name_prefix": lambda v: _like(f"{_escape(v)}%"),
        "name_contains": lambda v: _like(f"%{_escape(v)}%"),
        "group": _group,
        "model": lambda v: _BODY.c.model == v,
        "created_after": lambda v: created >= _naive(v),
        "created_before": lambda v: created < _naive(v),
        "modified_after": lambda v: modified >= _naive(v),
        "modified_before": lambda v: modified < _naive(v),
    }
    return [build[key](value) for key, value in where if value is not None]


def _rows(source=_JOINED):
    return sa.select(*_COLUMNS).select_from(source)


_GET = _rows().where(_INFO.c.name == sa.bindparam("key"))
_CONTAINS = sa.select(_INFO.c.id).where(_INFO.c.name == sa.bindparam("key"))


def _to_record(row) -> Record:
    rid, info_id, body_id, found_info, name, created, modified, found_body, model, contents, version = row
    if found_info is None:
        raise ValueError(f"catalog record id={rid!r} is missing info (info_id={info_id!r})")
    if found_body is None:
        raise ValueError(f"catalog record id={rid!r} is missing body (body_id={body_id!r})")
    if model is None:
        raise ValueError(f"catalog body id={body_id!r} has no model URI")
    return Record(
        id=rid,
        info=Info(name=name, date_created=created, date_modified=modified),
        body=Body(model=model, contents=contents, version=version),
    )


def _body_values(body: Body) -> dict[str, Any]:
    return {"model": body.model, "contents": body.contents, "version": body.version}


def _with_id(record: Record, rid: int) -> Record:
    return record.model_copy(update={"id": rid})


def _next_id(conn: sa.Connection, table: sa.Table) -> int:
    return (conn.execute(sa.select(sa.func.max(table.c.id))).scalar() or 0) + 1


def _lookup(conn: sa.Connection, names: Iterable[str]) -> dict[str, Any]:
    """Return the stored rows for *names*, keyed by name."""
    names = list(dict.fromkeys(names))
    found: dict[str, Any] = {}
    for start in range(0, len(names), _CHUNK):
        chunk = names[start:start + _CHUNK]
        for row in conn.execute(_rows().where(_INFO.c.name.in_(chunk))):
            found[row[4]] = row
    return found


class _Store:
    """Private SQLite storage behind :class:`Db`."""

    def __init__(self, url: str):
        self.engine = sa.create_engine(
            url, connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        _metadata.create_all(self.engine)
        self._shared = ":memory:" not in url
        if self._shared:
            with self.engine.connect() as conn:
                conn.execute(sa.text("PRAGMA journal_mode=WAL"))
                conn.execute(sa.text("PRAGMA busy_timeout=5000"))
                conn.commit()
        # One connection serves every call, so threads must take turns.
        self._lock = threading.RLock()
        self._open = self.engine.connect()
        self._conn: sa.Connection | None = None

    def close(self) -> None:
        self._open.close()
        self.engine.dispose(close=True)

    @contextmanager
    def transaction(self, commit: bool = True) -> Iterator[sa.Connection]:
        with self._lock:
            if self._conn is not None:
                yield self._conn
                return
            conn = self._conn = self._open
            try:
                yield conn
                if commit:
                    conn.commit()
                else:
                    conn.rollback()
            except BaseException:
                conn.rollback()
                raise
            finally:
                self._conn = None

    def _reserve(self, conn: sa.Connection) -> None:
        # Other processes may write to a file, so lock before choosing ids.
        if self._shared:
            conn.execute(_LOCK_FOR_WRITE)

    def _insert(self, conn: sa.Connection, records: Sequence[Record]) -> list[Record]:
        if not records:
            return []
        first_info = _next_id(conn, _INFO)
        first_body = _next_id(conn, _BODY)
        first_record = _next_id(conn, _RECORD)
        infos, bodies, links = [], [], []
        for offset, record in enumerate(records):
            info = record.info
            infos.append({
                "id": first_info + offset,
                "name": info.name,
                "date_created": _naive(info.date_created),
                "date_modified": _naive(info.date_modified),
            })
            bodies.append({"id": first_body + offset, **_body_values(record.body)})
            links.append({
                "id": first_record + offset,
                "info_id": first_info + offset,
                "body_id": first_body + offset,
            })
        try:
            conn.execute(_INFO.insert(), infos)
        except IntegrityError as exc:
            raise self._find_duplicate(conn, [r.info.name for r in records]) from exc
        conn.execute(_BODY.insert(), bodies)
        conn.execute(_RECORD.insert(), links)
        return [_with_id(record, first_record + i) for i, record in enumerate(records)]

    @staticmethod
    def _find_duplicate(conn: sa.Connection, names: list[str]) -> DuplicateRecordError:
        # SQLite undoes only the failed statement, so the earlier rows remain.
        taken = set(_lookup(conn, names))
        for name in names:
            if name in taken:
                return _duplicate(name)
            taken.add(name)
        return _duplicate(names[0])

    def insert(self, records: Sequence[Record]) -> list[Record]:
        with self.transaction() as conn:
            self._reserve(conn)
            return self._insert(conn, records)

    def upsert(self, records: Sequence[Record]) -> list[Record]:
        with self.transaction() as conn:
            self._reserve(conn)
            existing = _lookup(conn, (r.info.name for r in records))
            new: dict[str, Record] = {}
            for record in records:
                name = record.info.name
                if name not in existing and name not in new:
                    new[name] = record
            current = {r.info.name: r for r in self._insert(conn, list(new.values()))}
            keys = {}
            if len(new) + len(existing) < len(records):
                keys = {n: (row[1], row[2]) for n, row in _lookup(conn, new).items()}
            for name, row in existing.items():
                current[name] = _to_record(row)
                keys[name] = (row[1], row[2])

            changed: dict[str, Record] = {}
            for record in records:
                name = record.info.name
                if new.get(name) is record:
                    del new[name]
                    continue
                before = current[name]
                now = datetime.now(timezone.utc)
                if now <= before.info.date_modified:
                    now = before.info.date_modified + timedelta(microseconds=1)
                info = before.info.model_copy(update={"date_modified": now})
                current[name] = changed[name] = Record.model_construct(
                    id=before.id, info=info, body=record.body
                )
            if changed:
                conn.execute(_UPDATE_BODY, [
                    {"key": keys[n][1], **_body_values(r.body)} for n, r in changed.items()
                ])
                conn.execute(_UPDATE_INFO, [
                    {"key": keys[n][0], "date_modified": _naive(r.info.date_modified)}
                    for n, r in changed.items()
                ])
            return [current[r.info.name] for r in records]

    def get(self, name: str) -> Record | None:
        with self.transaction(commit=False) as conn:
            row = conn.execute(_GET, {"key": name}).first()
        return _to_record(row) if row is not None else None

    def contains(self, name: str) -> bool:
        with self.transaction(commit=False) as conn:
            found = conn.execute(_CONTAINS, {"key": name})
            return found.first() is not None

    def delete(self, name: str) -> bool:
        with self.transaction() as conn:
            row = conn.execute(
                sa.select(_RECORD.c.id, _RECORD.c.info_id, _RECORD.c.body_id)
                .select_from(_JOINED).where(_INFO.c.name == name)
            ).first()
            if row is None:
                return False
            conn.execute(_RECORD.delete().where(_RECORD.c.id == row[0]))
            conn.execute(_INFO.delete().where(_INFO.c.id == row[1]))
            conn.execute(_BODY.delete().where(_BODY.c.id == row[2]))
            return True

    def all(self) -> list[Record]:
        with self.transaction(commit=False) as conn:
            rows = conn.execute(_rows(_OUTER).order_by(_RECORD.c.id)).all()
        return [_to_record(row) for row in rows]

    def names(self, group: str | None) -> list[str]:
        statement = sa.select(_INFO.c.name).select_from(_JOINED).order_by(_RECORD.c.id)
        if group is not None:
            statement = statement.where(_group(group))
        with self.transaction(commit=False) as conn:
            return list(conn.execute(statement).scalars())

    def query(self, where: RecordFilter, order_by: str, offset: int, limit: int | None) -> Page:
        key = order_by.removeprefix("-")
        if key not in _ORDER:
            raise ValueError(f"cannot order by {order_by!r}; choose from {', '.join(_ORDER)}")
        if offset < 0 or (limit is not None and limit < 0):
            raise ValueError("offset and limit must not be negative")
        direction = "desc" if order_by.startswith("-") else "asc"
        conditions = _conditions(where)
        statement = (
            _rows()
            .where(*conditions)
            .order_by(getattr(_ORDER[key], direction)(), getattr(_RECORD.c.id, direction)())
            .offset(offset)
            .limit(limit)
        )
        count = sa.select(sa.func.count()).select_from(_JOINED).where(*conditions)
        with self.transaction(commit=False) as conn:
            total = conn.execute(count).scalar_one()
            rows = conn.execute(statement).all()
        return Page((_to_record(row) for row in rows), total)

    def set_class(self, model_uri: str) -> None:
        with self.transaction() as conn:
            conn.execute(sa.text(
                f"CREATE TABLE IF NOT EXISTS {_META_TABLE} "
                "(id INTEGER PRIMARY KEY, model_uri TEXT NOT NULL)"
            ))
            conn.execute(
                sa.text(f"INSERT OR REPLACE INTO {_META_TABLE} (id, model_uri) VALUES (1, :uri)"),
                {"uri": model_uri},
            )

    def copy_to(self, other: _Store) -> None:
        """Copy every row into the empty store *other*."""
        with self._lock, other._lock:
            if self._conn is not None:
                # SQLite cannot back up a connection inside a write transaction.
                other.insert(self.all())
                return
            source = self._open.connection.dbapi_connection
            source.backup(other._open.connection.dbapi_connection)

    def checkpoint(self) -> None:
        with self.transaction() as conn:
            conn.execute(sa.text("PRAGMA wal_checkpoint(TRUNCATE)"))


# -- catalog ------------------------------------------------------------------

@lru_cache(maxsize=4096)
def _is_allowed(model: type, allowed: tuple[type, ...]) -> bool:
    return issubclass(model, allowed)


def _is_model_class(value: Any) -> bool:
    return isinstance(value, type) and issubclass(value, base.BaseModel)


def _allowed_tuple(cls: type, value: Any) -> tuple[type, ...]:
    allowed = (value,) if isinstance(value, type) else value
    if not isinstance(allowed, (tuple, list)) or not all(map(_is_model_class, allowed)):
        raise TypeError(
            f"{cls.__qualname__}.allowed_models must be a BaseModel subclass "
            f"or a tuple of them, got {value!r}"
        )
    # An empty tuple used to mean "any model".
    return tuple(allowed) or (base.BaseModel,)


def _mapping(obj: Any) -> dict | None:
    """Return *obj* as a mapping, parsing JSON or YAML text."""
    if isinstance(obj, str):
        from pyswark.core.io.codecs import parse

        try:
            obj = parse(obj)
        except ValueError:
            return None
        if isinstance(obj, list) and len(obj) == 1:
            obj = obj[0]
    return dict(obj) if isinstance(obj, Mapping) else None


def _cannot_store(obj: Any, name: str | None = None) -> TypeError:
    where = f" (name={name!r})" if name else ""
    return TypeError(f"cannot store a value of type {type(obj).__name__}{where}")


def _load_record(item: Any) -> Record:
    if isinstance(item, Record):
        return item
    if ser_des.isSerializedDict(item):
        return ser_des.fromDict(item)
    return Record.model_validate(item)


class Db(base.BaseModel):
    """A catalog of named records, held in memory or in a file.

    ``Db()`` creates an in-memory catalog and :meth:`open` opens a file.
    Subclasses restrict what can be stored with ``allowed_models``, build
    models from plain input with ``default_model``, and customize conversion
    with :meth:`to_model`, :meth:`default_name`, and :meth:`resolve_name`.
    """

    allowed_models: ClassVar[type | tuple[type, ...]] = (base.BaseModel,)
    """Model class, or tuple of classes, this catalog accepts. Subclasses count."""
    default_model: ClassVar[type | None] = None
    """Model class built from a dict or from JSON or YAML text."""

    catalogPath: Path | None = Field(default=None, description="SQLite file, or None in memory")
    engine_url: str = Field(default="", description="SQLAlchemy URL override")

    _store: _Store | None = PrivateAttr(default=None)

    @classmethod
    def __pydantic_init_subclass__(cls, **kwargs: Any) -> None:
        super().__pydantic_init_subclass__(**kwargs)
        cls.allowed_models = _allowed_tuple(cls, cls.allowed_models)
        default = cls.default_model
        if default is None:
            return
        if not _is_model_class(default):
            raise TypeError(
                f"{cls.__qualname__}.default_model must be a BaseModel subclass, got {default!r}"
            )
        if not issubclass(default, cls.allowed_models):
            raise TypeError(
                f"{cls.__qualname__}.default_model {default.__qualname__} "
                "is not covered by allowed_models"
            )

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
    def open(cls, path: PathLike, *, format: str | None = None) -> Self:
        """Open the catalog at *path*, starting an empty one when it is missing.

        The extension picks the format: ``.pjson``, ``.json``, ``.yaml``, or
        SQLite for ``.db`` and anything else. A ``.gluedb`` file may be SQLite
        or JSON. SQLite catalogs save every write at once. Other formats load
        into memory and reach the file on :meth:`save`.

        A file saved by a subclass of this class opens as that subclass.
        Raises :class:`InvalidCatalogError` when the file is not a catalog.
        """
        path = Path(path)
        if path.is_dir():
            raise InvalidCatalogError(f"{path} is a directory")
        kind = files.choose(path, format)
        if kind != "db":
            return cls._open_flat(path, kind)

        _check_file(path)
        created = not path.exists() or path.stat().st_size == 0
        path.parent.mkdir(parents=True, exist_ok=True)
        saved = None if created else _stored_class(path)
        target = saved if saved is not None and issubclass(saved, cls) else cls
        db = target(catalogPath=path)
        store = db._storage()
        if created:
            store.set_class(type(db).getModelUri())
        return db

    @classmethod
    def _open_flat(cls, path: Path, kind: str) -> Self:
        if not path.exists():
            db = cls()
        else:
            try:
                data = files.load(path, kind)
                db = cls._from_envelope(data) if kind == "pjson" else cls.from_dict(
                    {} if data is None and kind == "yaml" else data
                )
            except (ValueError, TypeError) as exc:
                raise InvalidCatalogError(f"{path} is not a {kind} catalog: {exc}") from exc
        db._bind(path, kind)
        return db

    @classmethod
    def _from_envelope(cls, data: Any) -> Self:
        if not ser_des.isSerializedDict(data):
            raise ValueError("expected keys 'model' and 'contents'")
        saved = _catalog_class(data["model"])
        if saved is None:
            raise ValueError(f"{data['model']!r} is not a catalog class")
        if issubclass(saved, cls):
            return ser_des.fromDict(data)
        return cls.model_validate(data["contents"])

    def _bind(self, path: Path, kind: str) -> None:
        # Undeclared, so the source file does not affect equality.
        self._source = (path.resolve(), kind)

    @property
    def _origin(self) -> tuple[Path, str] | None:
        if self.catalogPath is not None:
            return self.catalogPath.resolve(), "db"
        return getattr(self, "_source", None)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Self:
        """Build an in-memory catalog from a plain ``{name: value}`` mapping."""
        if not isinstance(data, Mapping):
            raise TypeError(f"expected a mapping of names to values, got {type(data).__name__}")
        db = cls()
        records = []
        for name, value in data.items():
            model = db._from_plain(value)
            body = model if isinstance(model, Body) else Body(model=model)
            records.append(db._checked(Record(info=Info(name=db._key(str(name))), body=body)))
        if records:
            db._storage().insert(records)
        return db

    def to_dict(self) -> dict[str, Any]:
        """Return the records as a plain ``{name: value}`` mapping.

        Raises ``TypeError`` when a value would not come back unchanged.
        """
        plain = {}
        for record in self.records:
            name, model = record.info.name, record.to_model()
            try:
                value = self._to_plain(model)
                restored = self._from_plain(_plain_round_trip(value))
                lossless = type(restored) is type(model) and files.same(
                    self._to_plain(restored), value
                ) and restored == model
            except (TypeError, ValueError):
                lossless = False
            if not lossless:
                raise TypeError(
                    f"record {name!r} ({type(model).__name__}) would lose its type in a "
                    'plain format; use format="pjson"'
                )
            plain[name] = value
        return plain

    def _from_plain(self, value: Any) -> base.BaseModel:
        if self.default_model is not None and isinstance(value, Mapping):
            return self.default_model(**value)
        return self.to_model(value)

    def _to_plain(self, model: base.BaseModel) -> Any:
        if isinstance(model, primitive.Interface):
            return model.value
        if self.default_model is not None and type(model) is self.default_model:
            return model.model_dump(mode="json")
        raise TypeError(f"{type(model).__name__} has no plain form")

    @classmethod
    def open_saved(cls, path: PathLike, *, default: type[Db] | None = None) -> Db:
        """Open an existing catalog as the class that saved it.

        Files that do not record a class open as *default*, or as this class.
        """
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"catalog not found: {path}")
        if files.choose(path) == "db":
            _check_file(path)
            if _stored_class(path) is None and default is not None:
                return default.open(path)
        return cls.open(path)

    def save(
        self, path: PathLike | None = None, *, overwrite: bool = False, format: str | None = None
    ) -> None:
        """Save this catalog.

        Without *path*, or with the path it was opened from, this updates that
        file. Any other *path* receives a copy, and replacing an existing file
        there needs ``overwrite=True``.
        """
        from pyswark.core import io

        origin = self._origin
        if path is None:
            if origin is None:
                raise ValueError("this catalog has no file; pass a path to save()")
            path = origin[0]
        path = Path(path).resolve()
        in_place = origin is not None and origin[0] == path
        kind = files.choose(path, format or (origin[1] if in_place else None))

        if kind != "db":
            path.parent.mkdir(parents=True, exist_ok=True)
            data = self._envelope() if kind == "pjson" else self.to_dict()
            io.write(data, path, format="json" if kind == "pjson" else kind,
                     overwrite=overwrite or in_place)
            if in_place and self.catalogPath is None:
                self._bind(path, kind)
            return
        if path.exists() and not (overwrite or in_place):
            raise io.CannotOverwrite(str(path))
        self._save_sqlite(path)

    def _save_sqlite(self, path: Path) -> None:
        path = Path(path).resolve()
        model_uri = type(self).getModelUri()
        if self.catalogPath is not None and self.catalogPath.resolve() == path and path.exists():
            self._storage().set_class(model_uri)
            return

        path.parent.mkdir(parents=True, exist_ok=True)
        staging = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
        store = _Store(f"sqlite:///{staging}")
        try:
            self._storage().copy_to(store)
            store.set_class(model_uri)
            store.checkpoint()
            store.close()
            _remove_files(path, _SIDECARS)
            staging.replace(path)
        finally:
            store.close()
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

    # -- extension points

    def to_model(self, obj: Any) -> base.BaseModel:
        """Return the model to store for *obj*.

        Models pass through. When ``default_model`` is set, a dict or JSON or
        YAML text builds that model. Otherwise plain values are wrapped. Raise
        ``TypeError`` for other input.
        """
        if isinstance(obj, base.BaseModel):
            return obj
        if self.default_model is not None:
            if (fields := _mapping(obj)) is not None:
                return self._build(self.default_model, fields)
        elif can_wrap(obj):
            return wrap(obj)
        raise _cannot_store(obj)

    def default_name(self, obj: Any) -> str | None:
        """Return a name for *obj* when the caller gave none.

        *obj* is the original input, with JSON or YAML text already parsed.
        By default a ``name`` key supplies it when ``default_model`` is set.
        """
        if self.default_model is not None and isinstance(obj, Mapping):
            return obj.get("name")
        return None

    def resolve_name(self, name: str) -> str:
        """Return the stored form of *name*. Every lookup and write uses this."""
        return name

    @staticmethod
    def _build(model: type, fields: Mapping[str, Any]) -> base.BaseModel:
        fields = dict(fields)
        if "name" not in model.model_fields:
            fields.pop("name", None)
        return model(**fields)

    def _key(self, name: Name) -> str:
        return self.resolve_name(_name(name))

    def _checked(self, record: Record) -> Record:
        allowed = self.allowed_models
        if base.BaseModel not in allowed:
            model = TypeCheck.importType(record.body.model)
            if not _is_allowed(model, allowed):
                raise ModelNotAllowedError(
                    f"type={model} is not an allowed subclass: {self.allowed_models}"
                )
        return record

    def _record(self, obj: Any, name: Name | None = None) -> Record:
        name = _name(name)
        if isinstance(obj, Record):
            key = self._key(name or obj.info.name)
            if key != obj.info.name:
                obj = Record(info=obj.info.clone(name=key), body=obj.body)
            return self._checked(obj)

        if isinstance(obj, Body):
            model = obj
        else:
            try:
                model = self.to_model(obj)
            except TypeError as exc:
                if name and str(exc).startswith("cannot store") and "name=" not in str(exc):
                    raise _cannot_store(obj, name) from None
                raise
            if not isinstance(model, base.BaseModel):
                raise _cannot_store(model, name)
        if not name:
            source = obj
            if isinstance(obj, str) and self.default_model is not None:
                source = _mapping(obj) or obj
            name = self.default_name(source)
        if not name:
            raise ValueError(f"name is required for type={type(model)}")
        body = model if isinstance(model, Body) else Body(model=model)
        return self._checked(Record(info=Info(name=self._key(name)), body=body))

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
        return self._storage().delete(self._key(name))

    @contextmanager
    def transaction(self) -> Iterator[Self]:
        """Group writes so they all commit, or all roll back on an error."""
        with self._storage().transaction():
            yield self

    # -- reads

    def get(self, name: Name) -> Record | None:
        """Return the record called *name*, or ``None``."""
        return self._storage().get(self._key(name))

    def __contains__(self, name: Name) -> bool:
        return self._storage().contains(self._key(name))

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
        if where.name is not None:
            where = where.model_copy(update={"name": self._key(where.name)})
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
        if self._store is not None or self.catalogPath is not None or self.engine_url:
            self._storage().copy_to(copy._storage())
        return copy

    def _envelope(self) -> dict[str, Any]:
        """Serialize this catalog with its records inline, even for a file."""
        data = base.BaseModel.model_dump(self, mode="json")
        data["catalogPath"] = None
        data["engine_url"] = ""
        if rows := self.records:
            data["records"] = [ser_des.toDict(rec) for rec in rows]
        return {"model": type(self).getModelUri(), "contents": data}

    def model_dump(self, *args, **kwargs):
        """Include the records of an in-memory catalog."""
        data = super().model_dump(*args, **kwargs)
        if self.catalogPath is None and (rows := self.records):
            data["records"] = [ser_des.toDict(rec) for rec in rows]
        return data

    # -- deprecated names

    getByName = _compat.forward("get", "getByName")
    deleteByName = _compat.forward("delete", "deleteByName")
    getNames = _compat.forward("names", "getNames")
    dispose = _compat.forward("close", "dispose")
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
