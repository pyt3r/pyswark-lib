"""Deprecated entry points. Use :mod:`pyswark.core.io` instead."""

from pyswark.core import _compat, io
from pyswark.core.io import _legacy


def read(uri, datahandler=None, **kw):
    """Deprecated. Use :func:`pyswark.core.io.read`."""
    _compat.warn("pyswark.core.io.api.read", "pyswark.core.io.read")
    return _legacy.read(uri, datahandler, kw)


def write(data, uri, datahandler=None, **kw):
    """Deprecated. Use :func:`pyswark.core.io.write`."""
    _compat.warn("pyswark.core.io.api.write", "pyswark.core.io.write")
    return _legacy.write(data, uri, datahandler, kw)


def isUri(uri):
    """Deprecated. Use :func:`pyswark.core.io.can_read`."""
    _compat.warn("pyswark.core.io.api.isUri", "pyswark.core.io.can_read")
    return io.can_read(uri)
