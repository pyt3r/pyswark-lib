from typing import Any

from pyswark.core import _compat
from pyswark.core.models.values import wrap


def Infer(inputs: Any):
    """Deprecated. Use :func:`pyswark.core.models.wrap`."""
    _compat.warn("Infer", "pyswark.core.models.wrap")
    return wrap(inputs)
