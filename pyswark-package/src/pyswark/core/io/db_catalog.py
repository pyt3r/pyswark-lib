"""Read and write catalogs stored as SQLite ``.db`` files."""

import sys
from pathlib import Path

def is_catalog(data) -> bool:
    """Whether *data* is a catalog, without importing the catalog module."""
    module = sys.modules.get("pyswark.core.models.db")
    return module is not None and isinstance(data, module.Db)


def read(path: Path):
    from pyswark.core.models.db import Db
    from pyswark.folio import Folio

    if not path.exists():
        raise FileNotFoundError(f"catalog not found: {path}")
    # Catalogs written before the class was recorded are Folio catalogs.
    return Db.open_saved(path, default=Folio)


def write(data, path: Path) -> None:
    if not is_catalog(data):
        raise TypeError(f"db format expects Db, got {type(data)}")
    # io.write has already checked whether replacing the file is allowed.
    data.save(path, format="db", overwrite=True)
