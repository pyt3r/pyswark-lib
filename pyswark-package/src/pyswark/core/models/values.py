"""Convert between plain Python values and serializable value models."""

from typing import Any

from pyswark.core.models import collection, primitive

_TYPES = {**primitive.TYPES, **collection.TYPES}


def can_wrap(value: Any) -> bool:
    """Return whether :func:`wrap` supports *value*, including nested items."""
    kind = type(value)
    if kind in primitive.TYPES:
        return True
    if kind is dict:
        return all(can_wrap(k) and can_wrap(v) for k, v in value.items())
    if kind in collection.TYPES:
        return all(can_wrap(item) for item in value)
    return False


def wrap(value: Any) -> primitive.Interface:
    """Wrap a plain value (``None``, a scalar, or a collection) in a model."""
    klass = _TYPES.get(type(value))
    if klass is None:
        raise ValueError(f"cannot wrap a value of type {type(value).__name__}")
    return klass(value)


def unwrap(model: primitive.Interface) -> Any:
    """Return the plain value held by a wrapped model."""
    if not isinstance(model, primitive.Interface):
        raise TypeError(f"cannot unwrap {type(model).__name__}; expected a wrapped value")
    return model.value
