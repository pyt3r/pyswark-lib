"""Protocol for models that produce a value."""

import inspect
from functools import cache
from typing import Any, Protocol, TypeGuard, runtime_checkable


@runtime_checkable
class Extractor(Protocol):
    """Any object whose ``extract()`` method returns the value it holds."""

    def extract(self) -> Any: ...


@cache
def _takes_no_arguments(cls: type) -> bool:
    method = getattr(cls, "extract", None)
    if not callable(method):
        return False
    try:
        inspect.signature(method).bind(None)
    except (TypeError, ValueError):
        return False
    return True


def is_extractor(obj: Any) -> TypeGuard[Extractor]:
    """Return whether ``obj.extract()`` can be called with no arguments.

    Containers such as catalogs also have an ``extract`` method, but theirs
    needs a name, so they do not count.
    """
    return isinstance(obj, Extractor) and _takes_no_arguments(type(obj))
