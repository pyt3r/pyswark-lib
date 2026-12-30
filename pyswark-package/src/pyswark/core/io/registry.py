"""Registry that maps format names, aliases, and extensions to codecs."""

import os
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from pyswark.core.models.uri import Uri


@dataclass(frozen=True)
class Format:
    """A named codec and the extensions that select it."""

    name: str
    read: Callable[..., Any]
    write: Callable[..., None] | None = None
    extensions: tuple[str, ...] = ()
    aliases: tuple[str, ...] = ()
    binary: bool = False
    compression: str | None = None
    read_defaults: Mapping[str, Any] = field(default_factory=dict)
    write_defaults: Mapping[str, Any] = field(default_factory=dict)
    local_path: bool = False


_by_name: dict[str, Format] = {}
_by_extension: dict[str, Format] = {}


def _key(value: str) -> str:
    return value.strip().lstrip(".").lower()


def register_format(
    name: str,
    *,
    read: Callable[..., Any],
    write: Callable[..., None] | None = None,
    extensions: Iterable[str] = (),
    aliases: Iterable[str] = (),
    binary: bool = False,
    compression: str | None = None,
    read_defaults: Mapping[str, Any] | None = None,
    write_defaults: Mapping[str, Any] | None = None,
    local_path: bool = False,
) -> Format:
    """Register a format, replacing any earlier format of the same name.

    ``read(fp, **options)`` decodes an open file and
    ``write(data, fp, **options)`` encodes into one. Leave *write* unset for a
    read-only format. The name, each alias, and each extension all work as an
    explicit ``format=`` value.

    *binary* opens the file in binary mode. *compression* is an fsspec
    compression name such as ``"gzip"``. With *local_path*, the codec receives
    a :class:`pathlib.Path` in place of an open file.
    """
    fmt = Format(
        name=_key(name),
        read=read,
        write=write,
        extensions=tuple(_key(e) for e in extensions),
        aliases=tuple(_key(a) for a in aliases),
        binary=binary,
        compression=compression,
        read_defaults=dict(read_defaults or {}),
        write_defaults=dict(write_defaults or {}),
        local_path=local_path,
    )
    for table in (_by_name, _by_extension):
        for key in [k for k, v in table.items() if v.name == fmt.name]:
            del table[key]
    for key in (fmt.name, *fmt.aliases, *fmt.extensions):
        _by_name[key] = fmt
    for ext in fmt.extensions:
        _by_extension[ext] = fmt
    return fmt


def get_format(name: str) -> Format:
    """Return the format registered under *name*, an alias, or an extension."""
    try:
        return _by_name[_key(name)]
    except KeyError:
        known = ", ".join(sorted({f.name for f in _by_name.values()}))
        raise ValueError(f"unknown format {name!r}; known formats: {known}") from None


def find_format(uri: str | os.PathLike[str] | Uri) -> Format | None:
    """Return the format with the longest extension matching *uri*, if any."""
    extension = _key(Uri.parse(uri).extension)
    while extension:
        if extension in _by_extension:
            return _by_extension[extension]
        extension = extension.partition(".")[2]
    return None
