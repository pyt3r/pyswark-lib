"""Typed filter for :meth:`pyswark.core.models.db.Db.query`."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator

from pyswark.core.models.info import to_utc
from pyswark.lib.pydantic.registry import model_uri


class RecordFilter(BaseModel):
    """Conditions a record must meet. Every condition that is set applies.

    Unknown fields and invalid values raise ``pydantic.ValidationError``.

    >>> RecordFilter(group="run", created_after="2026-01-01").group
    'run'
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str | None = None
    """Exact record name."""
    name_prefix: str | None = None
    """Records whose name starts with this text."""
    name_contains: str | None = None
    """Records whose name contains this text."""
    group: str | None = None
    """Records named *group* or starting with ``group-``."""
    model: str | None = None
    """Model class, or its serialized path, stored in the record."""
    created_after: datetime | None = None
    """Created at or after this time."""
    created_before: datetime | None = None
    """Created before this time."""
    modified_after: datetime | None = None
    """Modified at or after this time."""
    modified_before: datetime | None = None
    """Modified before this time."""

    @field_validator("model", mode="before")
    @classmethod
    def _model(cls, value: Any) -> Any:
        return model_uri(value) if isinstance(value, type) else value

    @field_validator(
        "created_after", "created_before", "modified_after", "modified_before", mode="before"
    )
    @classmethod
    def _time(cls, value: Any) -> Any:
        if value is None:
            return None
        if not isinstance(value, (str, datetime)):
            raise ValueError(f"expected a datetime or date string, got {value!r}")
        return to_utc(value)
