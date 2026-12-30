"""One immutable value for every URI and path that pyswark reads or writes."""

import os
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import PurePath
from typing import Any, Self
from urllib.parse import urlsplit

from pydantic import GetCoreSchemaHandler
from pydantic_core import core_schema

# Top-level domains that mark scheme-less input as a web address.
_TOP_LEVEL_DOMAINS = frozenset(
    "com net org edu gov info biz io co app dev ai cloud tech".split()
)
# Schemes that are also accepted without ``//``, as in ``file:data.csv``.
_SHORT_SCHEMES = frozenset(
    {"file", "file-absolute", "file-relative", "python", "pyswark", "http", "https"}
)
_SCHEME = re.compile(r"([A-Za-z][A-Za-z0-9+.-]*):(.*)", re.DOTALL)
_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?"
_BARE_HOST = re.compile(rf"({_LABEL}(?:\.{_LABEL})+)(?::[0-9]+)?(?:[/?#]\S*)?")


@dataclass(frozen=True, slots=True)
class Uri:
    """A parsed URI. Build one with :meth:`parse`.

    ``str(uri)`` returns the text it was parsed from. Parts that are absent
    are ``None``, except ``path`` and ``extension``, which are ``""``.

    Example
    -------
    >>> uri = Uri.parse("http://api:8000/data.csv?limit=5")
    >>> uri.scheme, uri.host, uri.port, uri.extension
    ('http', 'api', 8000, 'csv')
    """

    scheme: str
    """Lowercase scheme. Local paths report ``"file"``."""
    path: str
    """Path component. ``python`` paths have no leading slash."""
    location: str
    """The string to open: a plain path for files, otherwise a full URI."""
    username: str | None = None
    """User from ``user@host`` or from the ``scheme://@user/path`` form."""
    host: str | None = None
    """Lowercase host name, or the bucket for object stores."""
    port: int | None = None
    """Explicit port number."""
    query: str | None = None
    """Text after ``?``."""
    fragment: str | None = None
    """Text after ``#``."""
    _raw: str = field(default="", repr=False, compare=False)

    @classmethod
    def parse(cls, value: "str | os.PathLike[str] | Uri") -> Self:
        """Parse a URI string or path.

        An explicit scheme is always honored. Any scheme works in the
        ``scheme://`` form, and ``file``, ``python``, ``pyswark``, ``http``,
        and ``https`` also work without the slashes.

        Input without a scheme is a local file unless it starts with ``www.``
        or its host ends in a known top-level domain, such as ``example.com``.
        Those are read as ``https``. A :class:`os.PathLike` is always a file.

        Raises ``ValueError`` for empty or malformed input.
        """
        if isinstance(value, cls):
            return value
        if isinstance(value, os.PathLike):
            text = _check_text(os.fspath(value))
            return _local(cls, text, text)
        return _parse(cls, _check_text(value))

    @property
    def extension(self) -> str:
        """Everything after the first dot of the file name, e.g. ``"csv.gz"``."""
        if self.scheme == "python":
            return ""
        name = self.path.rstrip("/").rpartition("/")[2].lstrip(".")
        return name.partition(".")[2]

    def __str__(self) -> str:
        return self._raw or self.location

    @classmethod
    def __get_pydantic_core_schema__(
        cls, source: Any, handler: GetCoreSchemaHandler
    ) -> core_schema.CoreSchema:
        """Let pydantic fields hold a ``Uri`` and serialize it as text."""
        return core_schema.no_info_plain_validator_function(
            cls.parse,
            serialization=core_schema.plain_serializer_function_ser_schema(str),
            json_schema_input_schema=core_schema.str_schema(),
        )


def _check_text(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"expected a non-empty URI string, got {value!r}")
    return value


@lru_cache(maxsize=1024)
def _parse(cls: type[Uri], text: str) -> Uri:
    match = _SCHEME.fullmatch(text)
    if match:
        scheme, rest = match[1].lower(), match[2]
        if rest.startswith("//") or scheme in _SHORT_SCHEMES:
            return _with_scheme(cls, text, scheme, rest)

    bare = _BARE_HOST.fullmatch(text)
    if bare:
        host = bare[1].lower()
        if host.startswith("www.") or host.rpartition(".")[2] in _TOP_LEVEL_DOMAINS:
            return _remote(cls, text, f"https://{text}")

    return _local(cls, text, text)


def _with_scheme(cls: type[Uri], text: str, scheme: str, rest: str) -> Uri:
    stripped = rest.lstrip("/")

    if scheme == "python":
        if not stripped:
            raise ValueError(f"missing import path in {text!r}")
        return cls(scheme=scheme, path=stripped, location=f"python://{stripped}", _raw=text)

    if scheme == "pyswark":
        path = _clean("/" + stripped)
        return cls(scheme=scheme, path=path, location=f"pyswark://{path}", _raw=text)

    if scheme == "file-absolute":
        return _local(cls, text, "/" + stripped)
    if scheme == "file-relative":
        return _local(cls, text, stripped or ".")
    if scheme == "file":
        return _local(cls, text, "/" + stripped if rest.startswith("/") else rest or ".")

    if not rest.startswith("//"):
        return _remote(cls, text, f"{scheme}://{stripped}")
    return _remote(cls, text, text)


def _clean(path: str) -> str:
    """Collapse repeated and trailing slashes, as ``pathlib`` does."""
    if path.startswith("//"):
        path = "/" + path.lstrip("/")
    return str(PurePath(path))


def _local(cls: type[Uri], text: str, path: str) -> Uri:
    path = _clean(path)
    return cls(scheme="file", path=path, location=path, _raw=text)


def _remote(cls: type[Uri], text: str, location: str) -> Uri:
    parts = urlsplit(location)
    username, host = parts.username or None, parts.hostname
    if parts.netloc.startswith("@") and host:
        # ``scheme://@user/path`` names a stored credential.
        username, host = parts.netloc[1:].partition(":")[0], None
    return cls(
        scheme=parts.scheme,
        path=parts.path,
        location=location,
        username=username,
        host=host,
        port=parts.port,
        query=parts.query or None,
        fragment=parts.fragment or None,
        _raw=text,
    )
