"""Folio: a lightweight artifact registry for Python projects.

A :class:`Folio` catalog keeps settings, Python objects, and links to files
under names. :meth:`Base.extract` returns the value behind any of them.
"""

from pyswark.core.models.db import (
    CatalogError,
    DuplicateRecordError,
    InvalidCatalogError,
    ModelNotAllowedError,
    RecordNotFoundError,
)
from pyswark.folio.errors import (
    CatalogCheckError,
    ChecksumMismatchError,
    DecodeError,
    ExtractError,
    InvalidRecordError,
    MissingDependencyError,
    ResourceNotFoundError,
    UnsupportedFormatError,
)
from pyswark.folio.folio import Base, Folio
from pyswark.folio.hub import Hub
from pyswark.folio.info import RecordInfo
from pyswark.folio.models.iomodel import IoModel

__all__ = [
    "Base",
    "CatalogCheckError",
    "CatalogError",
    "ChecksumMismatchError",
    "DecodeError",
    "DuplicateRecordError",
    "ExtractError",
    "Folio",
    "Hub",
    "InvalidCatalogError",
    "InvalidRecordError",
    "IoModel",
    "MissingDependencyError",
    "ModelNotAllowedError",
    "RecordInfo",
    "RecordNotFoundError",
    "ResourceNotFoundError",
    "UnsupportedFormatError",
]
