"""A description of one record that leaves out its contents."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal


@dataclass(frozen=True)
class RecordInfo:
    """What a catalog knows about a record. ``print()`` shows it as a summary.

    >>> print(RecordInfo(name="window", kind="inline", type="int"))
    Name:      window
    Kind:      inline
    Type:      int
    """

    name: str
    """Record name."""
    kind: Literal["inline", "link"]
    """``"inline"`` for a stored value, ``"link"`` for data stored elsewhere."""
    type: str
    """Python type of a plain value, such as ``"dict"``, or the model class name."""
    uri: str | None = None
    """Location of linked data."""
    format: str | None = None
    """Format used to read linked data, from the record or the extension."""
    metadata: dict[str, Any] = field(default_factory=dict)
    """Metadata stored on a link."""
    checksum: str | None = None
    """Pinned checksum of linked data."""
    created: datetime | None = None
    """When the record was created. ``None`` in ``.json`` and ``.yaml`` catalogs."""
    modified: datetime | None = None
    """When the record last changed. ``None`` in ``.json`` and ``.yaml`` catalogs."""

    def __str__(self) -> str:
        rows = [
            ("Name", self.name),
            ("Kind", self.kind),
            ("Type", self.type),
            ("URI", self.uri),
            ("Format", self.format),
            ("Metadata", ", ".join(f"{k}={v}" for k, v in self.metadata.items()) or None),
            ("Checksum", self.checksum),
            ("Created", self.created and self.created.isoformat(timespec="seconds")),
            ("Modified", self.modified and self.modified.isoformat(timespec="seconds")),
        ]
        return "\n".join(f"{label + ':':<11}{value}" for label, value in rows if value is not None)
