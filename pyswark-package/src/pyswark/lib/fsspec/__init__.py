"""Filesystem helpers. Importing this module registers the ``python`` protocol."""

from typing import Any

import fsspec

from pyswark.lib.fsspec.python import PythonFile, PythonFileSystem

fsspec.register_implementation(
    "python",
    "pyswark.lib.fsspec.python.PythonFileSystem",
    clobber=True,
)


def open(uri: str, mode: str = "rb", **kwargs: Any) -> Any:
    """Open ``uri``. ``python:path`` is accepted as well as ``python://path``."""
    if uri.startswith("python:") and not uri.startswith("python://"):
        return filesystem("python").open(uri, mode=mode, **kwargs)
    return fsspec.open(uri, mode=mode, **kwargs)


def filesystem(protocol: str, **kwargs: Any) -> Any:
    """Return the fsspec filesystem for ``protocol``."""
    return fsspec.filesystem(protocol, **kwargs)


__all__ = [
    "PythonFile",
    "PythonFileSystem",
    "filesystem",
    "open",
]
