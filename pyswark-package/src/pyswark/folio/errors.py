"""Errors raised by Folio catalogs.

Each error also subclasses a matching builtin exception, so
``except FileNotFoundError`` catches a missing file.
"""

from __future__ import annotations

from collections.abc import Iterable

from pyswark.core.models.db import CatalogError


class ExtractError(CatalogError):
    """A record exists but its value could not be produced.

    ``name`` is the record's name and ``uri`` is where its data lives, or
    ``None`` for an inline record. ``__cause__`` holds the original exception.
    """

    name: str | None = None
    uri: str | None = None


class ResourceNotFoundError(ExtractError, FileNotFoundError):
    """The data a record links to does not exist."""


class UnsupportedFormatError(ExtractError, ValueError):
    """No known format can read the linked data."""


class InvalidRecordError(ExtractError, ValueError):
    """The stored record, or the way it describes its data, is invalid."""


class MissingDependencyError(ExtractError, ImportError):
    """Reading the data needs a package that is not installed."""


class DecodeError(ExtractError, ValueError):
    """The data was found but could not be decoded."""


class CatalogCheckError(CatalogError, ValueError):
    """Required records are missing or have the wrong type.

    ``problems`` lists one message per record.
    """

    problems: tuple[str, ...] = ()


class ChecksumMismatchError(CatalogError, ValueError):
    """Linked data changed after its checksum was pinned.

    ``names`` lists every record whose data changed.
    """

    names: tuple[str, ...] = ()


def _where(name: str, uri: str | None) -> str:
    return f"record {name!r}" if uri is None else f"record {name!r} ({uri})"


def _extract_error(kind: type[ExtractError], name: str, uri: str | None, reason: str):
    error = kind(f"cannot extract {_where(name, uri)}: {reason}")
    error.name, error.uri = name, uri
    return error


def _check_error(problems: Iterable[str]) -> CatalogCheckError:
    problems = tuple(problems)
    count = "1 problem" if len(problems) == 1 else f"{len(problems)} problems"
    error = CatalogCheckError(f"catalog check found {count}:\n" + "\n".join(
        f"- {problem}" for problem in problems
    ))
    error.problems = problems
    return error


def _mismatch_error(mismatches: dict[str, str]) -> ChecksumMismatchError:
    lines = [f"{_where(name, uri)} changed since it was pinned" for name, uri in mismatches.items()]
    error = ChecksumMismatchError("checksum mismatch:\n" + "\n".join(f"- {line}" for line in lines))
    error.names = tuple(mismatches)
    return error
