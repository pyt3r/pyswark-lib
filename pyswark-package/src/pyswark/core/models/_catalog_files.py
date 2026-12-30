"""Choose and apply the file formats a catalog can be stored in."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import yaml

FLAT_FORMATS = ("pjson", "json", "yaml")
FORMATS = ("db", *FLAT_FORMATS)


def choose(path: Path, format: str | None = None) -> str:
    """Return the catalog format for *path*. Unknown extensions mean SQLite."""
    from pyswark.core.io.registry import find_format, get_format

    if format:
        name = get_format(format).name
        if name not in FORMATS:
            raise ValueError(f"cannot store a catalog as {format!r}; choose from {', '.join(FORMATS)}")
        return name
    found = find_format(path)
    return found.name if found is not None and found.name in FORMATS else "db"


def load(path: Path, format: str) -> Any:
    text = path.read_text(encoding="utf-8")
    if format == "yaml":
        try:
            return yaml.safe_load(text)
        except yaml.YAMLError as exc:
            raise ValueError(str(exc)) from exc
    return json.loads(text)


def same(left: Any, right: Any) -> bool:
    """Compare plain values strictly, so ``1`` differs from ``True`` and ``1.0``."""
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return len(left) == len(right) and all(
            (type(a), a) == (type(b), b) and same(left[a], right[b])
            for a, b in zip(left, right, strict=True)
        )
    if isinstance(left, (list, tuple)):
        return len(left) == len(right) and all(map(same, left, right))
    if isinstance(left, float) and math.isnan(left):
        return math.isnan(right)
    return left == right
