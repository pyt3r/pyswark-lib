"""Resolve a dotted import path to the object it names.

``locate`` imports the longest module prefix of the path and then walks the
remaining attributes. A missing module or attribute raises ``LookupError``.
The object's own value is never treated as missing, so ``[]``, ``0``, and
``None`` are returned as themselves.

Importing a path executes that module. Only locate paths from sources you trust.
"""

import importlib
import sys
from types import ModuleType
from typing import Any


def locate(path: str, *, reload: bool = False) -> Any:
    """Return the object at ``path``.

    ``reload=True`` reloads the longest already-imported module prefix, then
    walks the attributes again. A module that is not imported yet is imported.
    """
    parts = path.split(".")
    if not path or any(not part.isidentifier() for part in parts):
        raise LookupError(path)
    if reload:
        _reload_imported(parts)
    last_missing: ModuleNotFoundError | None = None
    for split in range(len(parts), 0, -1):
        module_name = ".".join(parts[:split])
        try:
            module = importlib.import_module(module_name)
        except ModuleNotFoundError as exc:
            missing = exc.name or ""
            candidate_or_parent = missing == module_name or module_name.startswith(missing + ".")
            if candidate_or_parent:
                last_missing = exc
                continue
            raise
        obj: Any = module
        try:
            for attr in parts[split:]:
                obj = getattr(obj, attr)
        except AttributeError:
            continue
        return obj
    raise LookupError(path) from last_missing


def _reload_imported(parts: list[str]) -> None:
    for split in range(len(parts), 0, -1):
        name = ".".join(parts[:split])
        module = sys.modules.get(name)
        if isinstance(module, ModuleType):
            importlib.reload(module)
            return
