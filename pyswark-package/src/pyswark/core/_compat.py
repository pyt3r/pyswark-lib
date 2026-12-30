"""Helpers for keeping renamed public methods working for a while."""

import functools
import warnings
from collections.abc import Callable
from typing import Any


def warn(old: str, new: str) -> None:
    warnings.warn(f"{old} is deprecated; use {new}", DeprecationWarning, stacklevel=3)


def alias(method: Callable[..., Any], old: str) -> Callable[..., Any]:
    """Return *method* wrapped so that calling it as *old* warns."""

    @functools.wraps(method)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        warn(old, method.__name__)
        return method(*args, **kwargs)

    wrapper.__doc__ = f"Deprecated alias of ``{method.__name__}``."
    return wrapper


def forward(new: str, old: str) -> Callable[..., Any]:
    """Return a deprecated method that calls ``self.<new>``, honoring overrides."""

    def wrapper(self: Any, *args: Any, **kwargs: Any) -> Any:
        warn(old, new)
        return getattr(self, new)(*args, **kwargs)

    wrapper.__name__ = wrapper.__qualname__ = old
    wrapper.__doc__ = f"Deprecated alias of ``{new}``."
    return wrapper


def property_alias(method: Callable[..., Any], old: str) -> property:
    """Expose *method* as a deprecated property named *old*."""
    return property(alias(method, old), doc=f"Deprecated alias of ``{method.__name__}()``.")
