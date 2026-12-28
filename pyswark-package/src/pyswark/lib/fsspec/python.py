"""``python`` filesystem: a dotted import path opened as a read-only file."""

import os
from typing import Any

from fsspec import AbstractFileSystem

from pyswark.lib.locate import locate

_READ_MODES = frozenset({"rb", "r"})


class PythonFile:
    """Context manager around one import path. ``locate`` reads the object."""

    def __init__(self, path: str) -> None:
        self.path = path
        self.closed = False

    def __enter__(self) -> "PythonFile":
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()

    def close(self) -> None:
        self.closed = True

    def locate(self, *, reload: bool = False, reloadmodule: bool = False, **kwargs: Any) -> Any:
        """Return the object at this path. ``reload`` re-reads its module.

        ``reloadmodule`` is accepted as an alias of ``reload``. Extra keyword
        arguments are ignored so older I/O callers can still pass them through.
        """
        if self.closed:
            raise ValueError("I/O operation on closed file")
        try:
            return locate(self.path, reload=reload or reloadmodule)
        except LookupError as exc:
            raise FileNotFoundError(self.path) from exc


class PythonFileSystem(AbstractFileSystem):
    """Read-only filesystem of importable Python objects.

    Paths are dotted import paths. ``python://pkg.mod.NAME`` and
    ``python:pkg.mod.NAME`` both strip down to ``pkg.mod.NAME``.
    """

    protocol = "python"

    def __init__(self, **storage_options: Any) -> None:
        super().__init__(**storage_options)

    @classmethod
    def _strip_protocol(cls, path: Any) -> Any:
        if isinstance(path, list):
            return [cls._strip_protocol(item) for item in path]
        text = path if isinstance(path, str) else os.fspath(path)
        if text.startswith("python://"):
            return text[len("python://") :]
        if text.startswith("python:"):
            return text[len("python:") :]
        return text

    def open(self, path: str, mode: str = "rb", **kwargs: Any) -> PythonFile:
        """Return a ``PythonFile``. Does not import the path yet.

        Objects are read-only, so modes other than ``"rb"`` and ``"r"`` raise
        ``ValueError``. ``"r"`` is not wrapped as text: the file yields the
        Python object, not bytes.
        """
        if mode not in _READ_MODES:
            raise ValueError(f"python filesystem is read-only, got mode {mode!r}")
        return PythonFile(self._strip_protocol(path))

    def exists(self, path: str, **kwargs: Any) -> bool:
        try:
            locate(self._strip_protocol(path))
        except LookupError:
            return False
        return True

    def info(self, path: str, **kwargs: Any) -> dict[str, Any]:
        stripped = self._strip_protocol(path)
        if not self.exists(stripped):
            raise FileNotFoundError(stripped)
        return {"name": stripped, "type": "file", "size": None}
