"""A link to data stored outside a catalog."""

from __future__ import annotations

import os
import re
from typing import Any

from pydantic import Field, field_validator, model_validator

from pyswark.core import _compat, io
from pyswark.core.io import _legacy
from pyswark.core.models.uri import Uri
from pyswark.lib.pydantic import base

_LEGACY_READ = ("datahandler", "kw")
_LEGACY_WRITE = ("uriWrite", "datahandlerWrite", "kwWrite")
_CHECKSUM = re.compile(r"sha256:[0-9a-f]{64}")


def _empty(value: Any) -> bool:
    return not value


def _text(uri: Any) -> Any:
    if isinstance(uri, os.PathLike):
        return os.fspath(uri)
    return str(uri) if isinstance(uri, Uri) else uri


def _upgrade(data: dict) -> dict:
    """Translate the field names saved by older versions."""
    if not any(key in data for key in (*_LEGACY_READ, *_LEGACY_WRITE)):
        return data
    data = dict(data)
    handler, kw = (data.pop(key, None) for key in _LEGACY_READ)
    write_uri, write_handler, write_kw = (data.pop(key, None) for key in _LEGACY_WRITE)
    if "uri" not in data:
        return data
    uri, fmt, options, transport = _legacy.split(_text(data["uri"]), handler, kw)
    data["uri"] = uri
    for key, value in (("format", fmt), ("options", options), ("transport", transport)):
        if value:
            data.setdefault(key, value)
    if write_uri or write_handler or write_kw:
        data["target"] = {
            "uri": _text(write_uri) if write_uri else uri,
            "format": write_handler or fmt,
            "options": dict(write_kw or {}),
        }
    return data


class IoModel(base.BaseModel):
    """Where a piece of data lives and how to read and write it.

    >>> link = IoModel(uri="pyswark://data/df.csv")
    >>> link.model_dump()
    {'uri': 'pyswark://data/df.csv'}
    """

    uri: str
    """Location of the data."""
    format: str | None = Field(default=None, exclude_if=_empty)
    """Format name. By default the extension decides."""
    options: dict[str, Any] = Field(default_factory=dict, exclude_if=_empty)
    """Options for the format's decoder and encoder."""
    transport: dict[str, Any] = Field(default_factory=dict, exclude_if=_empty)
    """Options for reaching the data, such as HTTP headers."""
    target: IoModel | None = Field(default=None, exclude_if=_empty)
    """Separate location, format, and options for writes."""
    metadata: dict[str, Any] = Field(default_factory=dict, exclude_if=_empty)
    """Notes about the data, such as its source. Reading ignores them."""
    checksum: str | None = Field(default=None, exclude_if=_empty)
    """Expected ``sha256:<hex>`` digest of the file's bytes."""

    @model_validator(mode="before")
    @classmethod
    def _upgrade(cls, data: Any) -> Any:
        return _upgrade(data) if isinstance(data, dict) else data

    @field_validator("uri", mode="before")
    @classmethod
    def _uri(cls, uri: Any) -> Any:
        return _text(uri)

    @field_validator("checksum")
    @classmethod
    def _checksum(cls, checksum: str | None) -> str | None:
        if checksum is not None and not _CHECKSUM.fullmatch(checksum):
            raise ValueError("checksum must look like 'sha256:' followed by 64 hex digits")
        return checksum

    @field_validator("target", mode="before")
    @classmethod
    def _target(cls, target: Any) -> Any:
        target = _text(target)
        return {"uri": target} if isinstance(target, str) else target

    def read(self, **options: Any) -> Any:
        """Read the data. Extra *options* override the stored ones."""
        if self.format == "string":  # inline text saved by older versions
            return io.parse(self.uri)
        _legacy.load_fetcher(self.transport)
        return io.read(
            self.uri, format=self.format, transport=self.transport, **{**self.options, **options}
        )

    def write(self, data: Any, *, overwrite: bool | None = None, **options: Any) -> None:
        """Write *data* to ``target``, or to ``uri`` when there is no target."""
        dest = self.target or self
        merged = {**dest.options, **options}
        if overwrite is not None:
            merged["overwrite"] = overwrite
        io.write(data, dest.uri, format=dest.format, **merged)

    def exists(self) -> bool:
        """Return whether the data exists."""
        return io.exists(self.uri)

    def delete(self) -> None:
        """Delete the data."""
        io.delete(self.uri)

    extract = _compat.forward("read", "extract")
    load = _compat.forward("write", "load")
