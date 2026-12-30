"""GlueDb catalogs: named records that hold a value or link to data."""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any

from pyswark.core import _compat, extractor, io
from pyswark.core.models import db
from pyswark.core.models.db import ModelNotAllowedError, Name, RecordNotFoundError
from pyswark.core.models.uri import Uri
from pyswark.gluedb.models.iomodel import IoModel
from pyswark.lib.pydantic import base

__all__ = ["Base", "Db", "ModelNotAllowedError", "RecordNotFoundError"]


def _is_uri(text: str) -> bool:
    return "\n" not in text.strip() and io.can_read(text)


class Base(db.Db):
    """Base class for catalogs whose records produce a value.

    Subclass it and set only what you need:

    - ``allowed_models``: the model class or classes to accept.
    - ``default_model``: the class built from a dict or from JSON or YAML text.
    - ``to_model(obj)``: convert input into a model.
    - ``default_name(obj)``: supply a name when the caller gives none.
    - ``resolve_name(name)``: normalize names on every lookup and write.
    - ``extract_value(model)``: produce the value :meth:`extract` returns.

    The catalog always checks ``allowed_models`` and builds the record itself.
    """

    def extract_value(self, model: base.BaseModel) -> Any:
        """Return the value *model* holds. Models without one come back as is."""
        return model.extract() if extractor.is_extractor(model) else model

    def get_model(self, name: Name) -> base.BaseModel:
        """Return the model stored under *name*.

        Raises :class:`RecordNotFoundError` when there is no such record.
        """
        record = self.get(name)
        if record is None:
            raise RecordNotFoundError(f"no record named {db._name(name)!r}")
        return record.to_model()

    def extract(self, name: Name) -> Any:
        """Return the value of the record called *name*."""
        return self.extract_value(self.get_model(name))

    acquire = _compat.forward("get_model", "acquire")


class Db(Base):
    """A catalog of named values and links to outside data.

    Plain values such as ``60`` or ``{"window": 60}`` are stored inline. A
    ``Path``, a URI string, or a dict with a ``uri`` key becomes an
    :class:`~pyswark.gluedb.models.iomodel.IoModel`.

    >>> catalog = Db()
    >>> _ = catalog.post("pyswark://data/df.csv", name="prices")
    >>> _ = catalog.post({"window": 60}, name="config")
    >>> catalog.extract("config")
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

    def write(self, data: Any, name: Name, *, overwrite: bool = False) -> None:
        """Write *data* to the location linked by record *name*.

        An existing file needs ``overwrite=True``. Raises ``TypeError`` when
        the record holds an inline value.
        """
        model = self.get_model(name)
        if not isinstance(model, IoModel):
            raise TypeError(f"record {db._name(name)!r} holds inline data; use put() to change it")
        model.write(data, overwrite=overwrite or None)

    load = _compat.forward("write", "load")
