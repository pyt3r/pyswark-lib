"""Inspect, read, and hash the data behind a link on behalf of a catalog."""

from __future__ import annotations

import gzip
import hashlib
import zlib
from collections.abc import Callable
from typing import Any

import fsspec as _fsspec
import yaml

from pyswark.core import fsspec, io
from pyswark.core.io import _legacy
from pyswark.core.io import transport as _transport
from pyswark.core.models.db import _SQLITE_HEADER, CatalogError, InvalidCatalogError
from pyswark.core.models.uri import Uri
from pyswark.folio import errors
from pyswark.folio.models.iomodel import IoModel

_DECODE_ERRORS = (ValueError, EOFError, yaml.YAMLError, gzip.BadGzipFile, zlib.error)
_CHUNK = 1024 * 1024


def is_inline(link: IoModel) -> bool:
    """Older versions saved inline text in ``uri`` with the ``string`` format."""
    return link.format == "string"


def format_name(link: IoModel) -> str | None:
    """Return the format that would read *link*, without touching the data."""
    try:
        uri = Uri.parse(link.uri)
        if uri.scheme == "python":
            return "python"
        return io._choose(uri, link.format).name
    except ValueError:
        return link.format or None


def read(name: str, link: IoModel, load: Callable[[IoModel], Any]) -> Any:
    """Call ``load(link)`` and explain any failure in terms of record *name*."""
    if is_inline(link):
        try:
            return load(link)
        except ValueError as exc:
            # The original message repeats the stored text.
            raise errors._extract_error(
                errors.DecodeError, name, None, "the inline text is not JSON or YAML"
            ) from exc

    def fail(kind, reason):
        return errors._extract_error(kind, name, link.uri, str(reason))

    try:
        uri = Uri.parse(link.uri)
    except ValueError as exc:
        raise fail(errors.InvalidRecordError, exc) from exc
    try:
        fmt = _format(uri, link.format)
    except ValueError as exc:
        raise fail(errors.UnsupportedFormatError, exc) from exc
    try:
        _check_transport(uri, fmt, link.transport)
    except ValueError as exc:
        raise fail(errors.InvalidRecordError, exc) from exc

    try:
        return load(link)
    except Exception as exc:
        kind = _classify(exc)
        if kind is None:
            exc.add_note(f"while extracting {errors._where(name, link.uri)}")
            raise
        reason = "no such resource" if kind is errors.ResourceNotFoundError else str(exc)
        raise fail(kind, reason or type(exc).__name__) from exc


def _format(uri: Uri, name: str | None):
    if uri.scheme != "python":
        return io._choose(uri, name)
    if name not in (None, "", "python"):
        raise ValueError(f"python:// URIs take no format, got {name!r}")
    return None


def _check_transport(uri: Uri, fmt, transport) -> None:
    if fmt is None:
        return
    if uri.scheme in _transport.HTTP_SCHEMES:
        _legacy.load_fetcher(transport)
        fetcher = transport.get("fetcher", _transport.DEFAULT_FETCHER)
        if not callable(fetcher) and fetcher not in _transport._fetchers:
            _transport.fetch(uri, transport)  # raises before any request is made
        return
    if uri.scheme in ("file", "pyswark") or "::" in uri.location:
        return
    if uri.scheme not in _fsspec.available_protocols():
        raise ValueError(f"unknown protocol {uri.scheme!r}")
    if fmt.local_path:
        raise ValueError(f"format {fmt.name!r} needs a local file")


def _classify(exc: Exception) -> type[errors.ExtractError] | None:
    # Only a linked catalog's bad contents count as a decode failure. Other
    # catalog errors, such as a missing credential, keep their type.
    if isinstance(exc, CatalogError):
        return errors.DecodeError if isinstance(exc, InvalidCatalogError) else None
    if isinstance(exc, FileNotFoundError):
        return errors.ResourceNotFoundError
    if isinstance(exc, ImportError):
        return errors.MissingDependencyError
    if isinstance(exc, _DECODE_ERRORS):
        return errors.DecodeError
    return None


def checksum(link: IoModel) -> str:
    """Return the ``sha256:`` digest of the bytes stored at *link*."""
    if is_inline(link):
        raise ValueError("inline text has no file to checksum")
    uri = Uri.parse(link.uri)
    if uri.scheme == "python" or uri.scheme in _transport.HTTP_SCHEMES:
        raise ValueError(f"checksums need a file; {uri.scheme}:// URIs are not supported")
    fmt = io.get_format(link.format) if link.format else io.find_format(uri)
    if fmt is not None and fmt.name == "db":
        raise ValueError("checksums do not cover SQLite catalogs")

    fs, path = fsspec.resolve(uri, **link.transport)
    digest = hashlib.sha256()
    with fs.open(path, "rb") as fp:
        chunk = fp.read(_CHUNK)
        if chunk.startswith(_SQLITE_HEADER):
            raise ValueError("checksums do not cover SQLite catalogs")
        while chunk:
            digest.update(chunk)
            chunk = fp.read(_CHUNK)
    return f"sha256:{digest.hexdigest()}"
