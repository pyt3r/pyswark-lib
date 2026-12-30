"""Transports that move bytes between a URI and a codec."""

import gzip
import io
import os
import stat
import uuid
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import fsspec as _fsspec
from fsspec.implementations.local import LocalFileSystem

from pyswark.core import fsspec
from pyswark.core.io.registry import Format
from pyswark.core.models.uri import Uri
from pyswark.lib.locate import locate

type Fetcher = Callable[..., str | bytes]

DEFAULT_FETCHER = "curl_cffi"
HTTP_SCHEMES = frozenset({"http", "https"})


class CannotOverwrite(FileExistsError):
    """Raised when a write would replace an existing file without ``overwrite=True``."""


# -- HTTP ---------------------------------------------------------------------

def fetch_curl(
    url: str,
    *,
    impersonate: str = "chrome",
    proxy: str | None = None,
    timeout: float | tuple[float, float] = 30,
    headers: Mapping[str, str] | None = None,
    raise_for_status: bool = True,
    **options: Any,
) -> str | bytes:
    """GET *url* with :mod:`curl_cffi`, which presents a browser's TLS fingerprint.

    Extra *options* go to ``curl_cffi.requests.get``.
    """
    from curl_cffi import requests

    response = requests.get(
        url, impersonate=impersonate, proxy=proxy, timeout=timeout, headers=headers, **options
    )
    if raise_for_status:
        response.raise_for_status()
    return _Body(response.text, response.content)


class _Body(str):
    """Response text that also carries the undecoded bytes."""

    content: bytes

    def __new__(cls, text: str, content: bytes):
        body = super().__new__(cls, text)
        body.content = content
        return body


def fetch_fsspec(url: str, **options: Any) -> bytes:
    """GET *url* through fsspec's HTTP filesystem."""
    with _fsspec.open(url, "rb", **options) as fp:
        return fp.read()


_fetchers: dict[str, Fetcher] = {"curl_cffi": fetch_curl, "fsspec": fetch_fsspec}


def register_fetcher(name: str, fetcher: Fetcher) -> None:
    """Make *fetcher* available as ``transport={"fetcher": name}``.

    A fetcher is called as ``fetcher(url, **options)`` and returns the body as
    ``str`` or ``bytes``.
    """
    _fetchers[name] = fetcher


def fetch(uri: Uri, options: Mapping[str, Any]) -> str | bytes:
    options = dict(options)
    fetcher = options.pop("fetcher", DEFAULT_FETCHER)
    if not callable(fetcher):
        if fetcher not in _fetchers:
            known = ", ".join(sorted(_fetchers))
            raise ValueError(f"unknown fetcher {fetcher!r}; registered fetchers: {known}")
        fetcher = _fetchers[fetcher]
    return fetcher(uri.location, **options)


def body_stream(body: str | bytes, fmt: Format) -> io.IOBase:
    """Wrap a fetched body in the kind of stream *fmt* expects."""
    raw = body if isinstance(body, bytes) else getattr(body, "content", None)
    if fmt.compression == "gzip":
        raw = gzip.decompress(raw if raw is not None else body.encode())
        body = raw
    if fmt.binary:
        return io.BytesIO(raw if raw is not None else body.encode())
    return io.StringIO(body.decode() if isinstance(body, bytes) else str(body))


# -- Python -------------------------------------------------------------------

def load_python(uri: Uri, *, reload: bool = False, reloadmodule: bool = False) -> Any:
    """Return the object at a ``python://`` URI."""
    try:
        return locate(uri.path, reload=reload or reloadmodule)
    except LookupError as exc:
        raise FileNotFoundError(uri.path) from exc


# -- Files --------------------------------------------------------------------

def _mode(fmt: Format, mode: str) -> str:
    return mode + ("b" if fmt.binary else "t")


def read_file(uri: Uri, fmt: Format, transport: Mapping[str, Any], options: Mapping[str, Any]):
    fs, path = fsspec.resolve(uri, **transport)
    options = {**fmt.read_defaults, **options}
    if fmt.local_path:
        return fmt.read(_local(uri, fmt, fs, path), **options)
    with _open(fs, path, _mode(fmt, "r"), fmt.compression) as fp:
        data = fmt.read(fp, **options)
    if fmt.name == "pjson" and isinstance(fs, LocalFileSystem):
        from pyswark.core.io.db_catalog import is_catalog

        if is_catalog(data) and data.catalogPath is None:
            data._bind(Path(path), "pjson")
    return data


def write_file(data: Any, uri: Uri, fmt: Format, overwrite: bool, options: Mapping[str, Any]):
    if fmt.write is None:
        raise ValueError(f"format {fmt.name!r} is read-only")
    fs, path = fsspec.resolve(uri)
    options = {**fmt.write_defaults, **options}
    local = _local(uri, fmt, fs, path) if fmt.local_path else None

    exists = fs.exists(path)
    if exists and not overwrite:
        raise CannotOverwrite(str(uri))
    if local is not None:
        fmt.write(data, local, **options)
        return

    def encode(target):
        with _open(fs, target, _mode(fmt, "w"), fmt.compression) as fp:
            fmt.write(data, fp, **options)

    if exists and isinstance(fs, LocalFileSystem) and os.path.isfile(path):
        _replace_local(path, encode)
        return
    if exists:
        fs.rm(path)
    encode(path)


def _local(uri: Uri, fmt: Format, fs, path: str) -> Path:
    if not isinstance(fs, LocalFileSystem):
        raise ValueError(f"format {fmt.name!r} needs a local file, got {str(uri)!r}")
    return Path(path)


def _open(fs, path: str, mode: str, compression: str | None):
    if compression is None:
        return fs.open(path, mode)
    return _fsspec.core.OpenFile(fs, path, mode=mode, compression=compression)


def _replace_local(path: str, encode: Callable[[str], None]) -> None:
    """Write beside *path* and swap it in, so a failed write keeps the old file."""
    target = os.path.realpath(path)
    folder, name = os.path.split(target)
    staging = os.path.join(folder, f".{name}.{uuid.uuid4().hex}.tmp")
    mode = stat.S_IMODE(os.stat(target).st_mode)
    try:
        encode(staging)
        os.chmod(staging, mode)
        os.replace(staging, target)
    finally:
        if os.path.exists(staging):
            os.remove(staging)
