import hashlib
import json
from typing import Any

from pyswark.core import _compat
from pyswark.lib.pydantic import base, ser_des


def _canonical(value):
    """Return a JSON-ready form of *value* that keeps sets, tuples, and models apart."""
    if isinstance(value, base.BaseModel):
        return {"model": ser_des.toDict(value)}
    if isinstance(value, tuple):
        return {"tuple": [_canonical(v) for v in value]}
    if isinstance(value, (set, frozenset)):
        return {"set": sorted((_canonical(v) for v in value), key=_dumps)}
    if isinstance(value, list):
        return [_canonical(v) for v in value]
    if isinstance(value, dict):
        pairs = [[_canonical(k), _canonical(v)] for k, v in value.items()]
        return {"dict": sorted(pairs, key=lambda pair: _dumps(pair[0]))}
    return value


def _dumps(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _signature(value):
    try:
        # Plain JSON keeps the signatures that existing cache keys were built on.
        canonical = _dumps(value)
    except TypeError:
        canonical = _dumps(_canonical(value))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class Interface(base.BaseModel):
    inputs: Any

    def __init__(self, inputs):
        return super().__init__(inputs=inputs)

    def extract(self):
        raise NotImplementedError

    @property
    def value(self):
        """The plain Python value this model holds."""
        return self.extract()

    def asCollection(self):
        raise NotImplementedError


class Base(Interface):
    """A single scalar value."""

    def extract(self):
        return self.inputs

    def signature(self) -> str:
        """Stable hash of the value (for frame cache keys)."""
        return _signature(self.extract())

    def asCollection(self):
        from pyswark.core.models import collection
        return collection.List([self])


class Int(Base):
    inputs: int


class Float(Base):
    inputs: float


class String(Base):
    inputs: str


class Bool(Base):
    inputs: bool


class Null(Base):
    inputs: None = None

    def __init__(self, inputs=None):
        super().__init__(inputs)


TYPES = {
    int: Int,
    float: Float,
    str: String,
    bool: Bool,
    type(None): Null,
}


class Infer:
    """Deprecated. Use :func:`pyswark.core.models.wrap`."""

    TYPE_MAP = TYPES

    @classmethod
    def inScope(cls, inputs):
        _compat.warn("Infer.inScope", "pyswark.core.models.can_wrap")
        return type(inputs) in cls.TYPE_MAP

    def __new__(cls, inputs):
        _compat.warn("Infer", "pyswark.core.models.wrap")
        klass = cls.TYPE_MAP.get(type(inputs))
        if not klass:
            raise ValueError(f"cannot infer from type={type(inputs)}")
        return klass(inputs)
