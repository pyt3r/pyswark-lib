"""Read and write data at any URI.

The URI scheme picks the transport (a file, HTTP, or a Python import) and the
extension picks the format.

>>> from pyswark.core import io
>>> frame = io.read("pyswark://data/df.csv")
"""

import logging
from collections.abc import Mapping
from typing import Any

from pyswark.core import fsspec
from pyswark.core.fsspec import UriLike
from pyswark.core.io import transport as _transport
from pyswark.core.io.codecs import parse
from pyswark.core.io.registry import Format, find_format, get_format, register_format
from pyswark.core.io.transport import CannotOverwrite, register_fetcher
from pyswark.core.models.uri import Uri

__all__ = [
    "CannotOverwrite",
    "Format",
    "can_read",
    "delete",
    "exists",
    "find_format",
    "get_format",
    "open",
    "parse",
    "read",
    "register_fetcher",
    "register_format",
    "write",
]

logger = logging.getLogger(__name__)


def read(
    uri: UriLike,
    *,
    format: str | None = None,
    transport: Mapping[str, Any] | None = None,
    **options: Any,
) -> Any:
    """Read the data at *uri*.

    *format* overrides the format chosen from the extension. HTTP URLs with no
    known extension are read as text. *options* go to the format's decoder and
    override its defaults.

    *transport* holds options for reaching the data:

    - files: storage options for the fsspec filesystem
    - HTTP: ``fetcher`` (a registered name or a callable) and its options,
      such as ``headers``, ``proxy``, and ``timeout``
    - ``python://``: ``reload=True`` reloads the module first
    """
    uri = Uri.parse(uri)
    transport = dict(transport or {})
    logger.debug("reading %s", uri)

    if uri.scheme == "python":
        if format not in (None, "", "python"):
            raise ValueError(f"python:// URIs take no format, got {format!r}")
        if options:
            raise TypeError(f"unexpected options for a python:// URI: {sorted(options)}")
        return _transport.load_python(uri, **transport)

    fmt = _choose(uri, format)
    if uri.scheme in _transport.HTTP_SCHEMES:
        stream = _transport.body_stream(_transport.fetch(uri, transport), fmt)
        return fmt.read(stream, **{**fmt.read_defaults, **options})
    return _transport.read_file(uri, fmt, transport, options)


def write(
    data: Any,
    uri: UriLike,
    *,
    format: str | None = None,
    overwrite: bool = False,
    **options: Any,
) -> None:
    """Write *data* to *uri*.

    An existing file raises :class:`CannotOverwrite` unless *overwrite* is
    true. Local files are replaced atomically, so a failed write keeps the old
    contents. *options* go to the format's encoder.
    """
    uri = Uri.parse(uri)
    if uri.scheme == "python" or uri.scheme in _transport.HTTP_SCHEMES:
        raise ValueError(f"{uri.scheme}:// URIs are read-only")
    logger.debug("writing %s", uri)
    _transport.write_file(data, uri, _choose(uri, format), overwrite, options)


def open(
    uri: UriLike, mode: str = "rb", *, transport: Mapping[str, Any] | None = None
) -> Any:
    """Open *uri* as a raw file object."""
    return fsspec.open(uri, mode, **(transport or {}))


def exists(uri: UriLike) -> bool:
    """Return whether *uri* exists."""
    fs, path = fsspec.resolve(uri)
    return fs.exists(path)


def delete(uri: UriLike) -> None:
    """Delete the file at *uri*."""
    logger.debug("deleting %s", uri)
    fs, path = fsspec.resolve(uri)
    fs.rm(path)


def can_read(uri: Any) -> bool:
    """Return whether *uri* is something :func:`read` knows how to read.

    This checks the scheme and extension only. It does not touch the data.
    """
    try:
        parsed = Uri.parse(uri)
        if parsed.scheme != "python":
            _choose(parsed, None)
    except ValueError:
        return False
    return True


def _choose(uri: Uri, format: str | None) -> Format:
    if format:
        return get_format(format)
    fmt = find_format(uri)
    if uri.scheme in _transport.HTTP_SCHEMES and (fmt is None or fmt.local_path):
        return get_format("text")
    if fmt is None:
        raise ValueError(f"no format found for {str(uri)!r}; pass format=")
    return fmt
