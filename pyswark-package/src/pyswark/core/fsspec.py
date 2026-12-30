"""Filesystem access with credential injection.

A URI of the form ``scheme://@username/path`` names a stored credential. The
credential mapping is passed to the fsspec filesystem, and its ``path`` entry
is the root that the URI path is resolved against. ``pyswark://`` URIs resolve
inside the installed package. Every other URI goes straight to fsspec.

>>> from pyswark.core import fsspec
>>> with fsspec.open("pyswark://data/df.csv", "r") as fp:
...     _ = fp.readline()
"""

import os
from collections.abc import Callable, Mapping
from functools import cache
from pathlib import Path
from typing import Any

import fsspec as _fsspec
from fsspec.core import url_to_fs

import pyswark
from pyswark.core.models.uri import Uri
from pyswark.lib import fsspec as _lib_fsspec  # noqa: F401  (registers python://)

type UriLike = str | os.PathLike[str] | Uri
type CredentialProvider = Callable[[str, str], Mapping[str, Any]]


def _sekrets_credentials(username: str, scheme: str) -> Mapping[str, Any]:
    from pyswark.sekrets import api

    return api.get(username, scheme)


_provider: CredentialProvider = _sekrets_credentials
_PACKAGE_ROOT = Path(pyswark.__file__).parent

_fsspec.register_implementation(
    "gdrive2", "pyswark.core.fsspec:GDriveFileSystem", clobber=True
)


def set_credential_provider(provider: CredentialProvider | None) -> None:
    """Set the function that maps ``(username, scheme)`` to credentials.

    ``None`` restores the default, which reads from :mod:`pyswark.sekrets`.
    """
    global _provider
    _provider = provider or _sekrets_credentials


def filesystem(
    protocol: str, *, username: str | None = None, **options: Any
) -> _fsspec.AbstractFileSystem:
    """Return an fsspec filesystem, using *username*'s credentials when given."""
    protocol = protocol.lower()
    if username:
        credentials = _credentials(username, protocol)
        return _credentialed(protocol, username, credentials, options)
    return _fsspec.filesystem(protocol, **options)


def resolve(uri: UriLike, **options: Any) -> tuple[_fsspec.AbstractFileSystem, str]:
    """Return the filesystem and the path inside it for *uri*."""
    uri = Uri.parse(uri)
    if uri.scheme == "file":
        return _fsspec.filesystem("file", **options), uri.location
    if uri.scheme == "pyswark":
        return _fsspec.filesystem("file", **options), str(_PACKAGE_ROOT / uri.path.lstrip("/"))
    if uri.username and uri.host is None:
        credentials = _credentials(uri.username, uri.scheme)
        fs = _credentialed(uri.scheme, uri.username, credentials, options)
        return fs, _join(credentials.get("path", ""), uri.path)
    return url_to_fs(uri.location, **options)


def open(uri: UriLike, mode: str = "rb", **options: Any) -> Any:
    """Open *uri* on its filesystem. *options* go to ``fsspec.open``."""
    parsed = Uri.parse(uri)
    if parsed.scheme in ("file", "pyswark") or (parsed.username and parsed.host is None):
        fs, path = resolve(parsed)
        return fs.open(path, mode, **options)
    return _fsspec.open(parsed.location, mode, **options)


def _credentials(username: str, scheme: str) -> Mapping[str, Any]:
    return _provider(username.lower(), scheme)


def _credentialed(
    scheme: str, username: str, credentials: Mapping[str, Any], options: Mapping[str, Any]
) -> _fsspec.AbstractFileSystem:
    fs = _fsspec.filesystem(scheme, **{**credentials, **options})
    fs._pyswark_root = str(credentials.get("path", ""))
    return fs


def _join(root: str, path: str) -> str:
    return str(Path(root) / path.lstrip("/"))


def __getattr__(name: str) -> Any:
    if name == "GDriveFileSystem":
        return _gdrive_class()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


@cache
def _gdrive_class() -> type:
    import pydrive2.fs

    class GDriveFileSystem(pydrive2.fs.GDriveFileSystem):
        """Google Drive filesystem that accepts paths relative to the credential root."""

        protocol = "gdrive2"

        def open(self, path, *args, **kwargs):
            root = getattr(self, "_pyswark_root", None)
            if root is not None and path:
                root = str(Path(root))
                if not path.startswith(root):
                    path = _join(root, path)
            return super().open(path, *args, **kwargs)

    GDriveFileSystem.__qualname__ = "GDriveFileSystem"
    return GDriveFileSystem
