"""Folio catalogs: named records that hold a value or link to data."""

from __future__ import annotations

import enum
import os
from collections.abc import Mapping
from typing import Any, ClassVar

from pydantic import ValidationError

from pyswark.core import _compat, extractor, io
from pyswark.core.models import db
from pyswark.core.models.db import ModelNotAllowedError, Name, RecordNotFoundError
from pyswark.core.models.record import Record
from pyswark.core.models.uri import Uri
from pyswark.core.models.values import _TYPES
from pyswark.folio import _links, errors
from pyswark.folio.info import RecordInfo
from pyswark.folio.models.iomodel import IoModel
from pyswark.lib.pydantic import base

__all__ = ["Base", "Folio", "ModelNotAllowedError", "RecordNotFoundError"]

type Required = Mapping[Name, type | tuple[type, ...]]

_PLAIN = {model: kind for kind, model in _TYPES.items()}
# Built-in ``extract_value`` methods. Failures in these become extract errors.
_BUILTIN_EXTRACTORS: set = set()


def _is_uri(text: str) -> bool:
    return "\n" not in text.strip() and io.can_read(text)


def _type_name(model: base.BaseModel) -> str:
    kind = _PLAIN.get(type(model))
    if kind is None:
        return type(model).__name__
    return "None" if kind is type(None) else kind.__name__


def _required(value: Any, owner: str) -> dict[str, tuple[type, ...]]:
    """Validate a ``{name: type}`` declaration and normalize it."""
    if not isinstance(value, Mapping):
        raise TypeError(f"{owner} must map record names to types, got {value!r}")
    checked = {}
    for name, expected in value.items():
        if not isinstance(name, (str, enum.Enum)):
            raise TypeError(f"{owner} names must be strings or enum members, got {name!r}")
        kinds = expected if isinstance(expected, tuple) else (expected,)
        if not kinds or not all(isinstance(kind, type) for kind in kinds):
            raise TypeError(
                f"{owner}[{db._name(name)!r}] must be a type or a tuple of types, got {expected!r}"
            )
        checked[db._name(name)] = kinds
    return checked


def _matches(model: base.BaseModel, kinds: tuple[type, ...]) -> bool:
    plain = _PLAIN.get(type(model))
    for kind in kinds:
        if db._is_model_class(kind):
            if isinstance(model, kind):
                return True
        elif plain is not None and issubclass(plain, kind):
            if not (plain is bool and kind is int):  # True is not a count
                return True
        elif kind is object:
            return True
    return False


def _mismatch(name: str, model: base.BaseModel, kinds: tuple[type, ...]) -> str:
    expected = " or ".join(kind.__name__ for kind in kinds)
    return f"record {name!r} should be {expected}, got {_type_name(model)}"


def _load(record: Record) -> base.BaseModel:
    """Return the stored model, or raise :class:`InvalidRecordError`."""
    try:
        return record.to_model()
    except (ValueError, TypeError) as exc:
        reason = str(exc)
        if isinstance(exc, ValidationError):
            # Leave out the input values, which may be secrets.
            reason = "; ".join(
                f"{'.'.join(map(str, e['loc'])) or 'contents'}: {e['msg']}"
                for e in exc.errors(include_input=False)
            )
        raise errors._extract_error(
            errors.InvalidRecordError, record.info.name, None, f"invalid record: {reason}"
        ) from exc


class Base(db.Db):
    """Base class for catalogs whose records produce a value.

    Subclass it and set only what you need:

    - ``allowed_models``: the model class or classes to accept.
    - ``default_model``: the class built from a dict or from JSON or YAML text.
    - ``required``: ``{name: type}`` for records the catalog must hold.
    - ``to_model(obj)``: convert input into a model.
    - ``default_name(obj)``: supply a name when the caller gives none.
    - ``resolve_name(name)``: normalize names on every lookup and write.
    - ``extract_value(model)``: produce the value :meth:`extract` returns.

    The catalog always checks ``allowed_models`` and builds the record itself.
    """

    required: ClassVar[Required] = {}
    """Records this catalog must hold, as ``{name: type}``.

    A type is a model class or a plain type such as ``dict`` or ``int``.
    Writes reject the wrong type, and :meth:`check` reports missing records.
    """

    @classmethod
    def __pydantic_init_subclass__(cls, **kwargs: Any) -> None:
        super().__pydantic_init_subclass__(**kwargs)
        cls.required = _required(cls.required, f"{cls.__qualname__}.required")

    def extract_value(self, model: base.BaseModel) -> Any:
        """Return the value *model* holds. Models without one come back as is."""
        return model.extract() if extractor.is_extractor(model) else model

    def _record(self, obj: Any, name: Name | None = None) -> Record:
        record = super()._record(obj, name)
        if self.required:
            kinds = self._requirements(self.required).get(record.info.name)
            if kinds is not None:
                model = record.to_model()
                if not _matches(model, kinds):
                    raise errors._check_error([_mismatch(record.info.name, model, kinds)])
        return record

    def _requirements(self, required: Mapping[str, tuple[type, ...]]):
        return {self.resolve_name(name): kinds for name, kinds in required.items()}

    def _find(self, name: Name) -> Record:
        record = self.get(name)
        if record is None:
            raise RecordNotFoundError(f"no record named {db._name(name)!r}")
        return record

    def get_model(self, name: Name) -> base.BaseModel:
        """Return the model stored under *name*.

        Raises :class:`RecordNotFoundError` when there is no such record.
        """
        return self._find(name).to_model()

    def extract(self, name: Name) -> Any:
        """Return the value of the record called *name*.

        Raises :class:`RecordNotFoundError` when there is no such record and
        an :class:`~pyswark.folio.errors.ExtractError` when the record cannot
        be loaded or its linked data cannot be read.
        """
        record = self._find(name)
        return self._extract(record.info.name, _load(record))

    def _extract(self, name: str, model: base.BaseModel) -> Any:
        if type(self).extract_value not in _BUILTIN_EXTRACTORS:
            return self.extract_value(model)
        if isinstance(model, IoModel):
            return _links.read(name, model, self.extract_value)
        try:
            return self.extract_value(model)
        except Exception as exc:
            exc.add_note(f"while extracting {errors._where(name, None)}")
            raise

    def info(self, name: Name) -> RecordInfo:
        """Describe the record called *name* without reading linked data.

        The description leaves out inline values and transport options.
        """
        record = self._find(name)
        model = _load(record)
        origin = self._origin
        dated = origin is None or origin[1] not in ("json", "yaml")
        fields: dict[str, Any] = {
            "name": record.info.name,
            "kind": "inline",
            "type": _type_name(model),
            "created": record.info.date_created if dated else None,
            "modified": record.info.date_modified if dated else None,
        }
        if isinstance(model, IoModel):
            fields["metadata"] = dict(model.metadata)
            if not _links.is_inline(model):
                fields.update(
                    kind="link",
                    uri=model.uri,
                    format=_links.format_name(model),
                    checksum=model.checksum,
                )
        return RecordInfo(**fields)

    def check(self, required: Required | None = None) -> None:
        """Confirm that every required record exists and has the right type.

        *required* replaces the class's ``required`` for this call. Raises
        :class:`~pyswark.folio.errors.CatalogCheckError` listing every problem.
        Linked data is not read.
        """
        declared = self.required if required is None else _required(required, "required")
        problems = []
        for name, kinds in self._requirements(declared).items():
            record = self.get(name)
            if record is None:
                problems.append(f"record {name!r} is missing")
                continue
            model = _load(record)
            if not _matches(model, kinds):
                problems.append(_mismatch(name, model, kinds))
        if problems:
            raise errors._check_error(problems)

    acquire = _compat.forward("get_model", "acquire")


class Folio(Base):
    """A catalog of named values and links to outside data.

    Plain values such as ``60`` or ``{"window": 60}`` are stored inline. A
    ``Path``, a URI string, or a dict with a ``uri`` key becomes an
    :class:`~pyswark.folio.models.iomodel.IoModel`.

    >>> folio = Folio()
    >>> _ = folio.post("pyswark://data/df.csv", name="prices")
    >>> _ = folio.post({"window": 60}, name="analysis")
    >>> folio.extract("analysis")
    {'window': 60}
    """

    def to_model(self, obj: Any) -> base.BaseModel:
        if isinstance(obj, base.BaseModel):
            return obj
        if isinstance(obj, (os.PathLike, Uri)):
            return IoModel(uri=obj)
        if isinstance(obj, str) and _is_uri(obj):
            return IoModel(uri=obj)
        if isinstance(obj, Mapping) and "uri" in obj:
            return self._build(IoModel, obj)
        return super().to_model(obj)

    def _to_plain(self, model: base.BaseModel) -> Any:
        if isinstance(model, IoModel):
            return model.model_dump(mode="json")
        return super()._to_plain(model)

    def default_name(self, obj: Any) -> str | None:
        if isinstance(obj, Mapping) and "uri" in obj:
            return obj.get("name")
        return super().default_name(obj)

    def extract_value(self, model: base.BaseModel) -> Any:
        if isinstance(model, IoModel):
            model = model.read()
        return super().extract_value(model)

    def _link(self, name: Name, action: str) -> IoModel:
        model = self.get_model(name)
        if not isinstance(model, IoModel):
            raise TypeError(f"record {db._name(name)!r} holds inline data; {action}")
        return model

    def write(self, data: Any, name: Name, *, overwrite: bool = False) -> None:
        """Write *data* to the location linked by record *name*.

        An existing file needs ``overwrite=True``. A pinned checksum is
        refreshed. Raises ``TypeError`` when the record holds an inline value.
        """
        model = self._link(name, "use put() to change it")
        model.write(data, overwrite=overwrite or None)
        self._refresh(self._key(name), model)

    def _refresh(self, key: str, link: IoModel) -> Record | None:
        if not link.checksum:
            return None
        return self.put(link.model_copy(update={"checksum": _links.checksum(link)}), name=key)

    def pin(self, name: Name) -> Record:
        """Store the SHA-256 checksum of the file linked by record *name*.

        Returns the updated record. Call :meth:`save` to keep it in a
        ``.pjson``, ``.json``, or ``.yaml`` catalog. Raises ``ValueError`` for
        HTTP and ``python://`` URIs and for SQLite catalogs.
        """
        model = self._link(name, "only linked files can be pinned")
        return self.put(model.model_copy(update={"checksum": _links.checksum(model)}), name=name)

    def verify(self, name: Name | None = None) -> None:
        """Confirm that pinned files still match their checksums.

        Without *name*, every pinned record is checked. Raises
        :class:`~pyswark.folio.errors.ChecksumMismatchError` listing each
        record whose data changed, and ``ValueError`` when the named record
        has no checksum.
        """
        if name is None:
            links = {r.info.name: r.to_model() for r in self.records}
            links = {k: m for k, m in links.items() if isinstance(m, IoModel) and m.checksum}
        else:
            key = self._key(name)
            link = self._link(key, "only linked files have checksums")
            if not link.checksum:
                raise ValueError(f"record {key!r} has no checksum; call pin() first")
            links = {key: link}
        changed = {k: m.uri for k, m in links.items() if _links.checksum(m) != m.checksum}
        if changed:
            raise errors._mismatch_error(changed)

    load = _compat.forward("write", "load")


_BUILTIN_EXTRACTORS.update({Base.extract_value, Folio.extract_value})
