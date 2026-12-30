"""Read and write catalogs stored as SQLite ``.db`` files.

A ``.gluedb`` file may hold either SQLite or a catalog serialized as JSON.
"""

import sys
from pathlib import Path

from pyswark.core.models._catalog_files import holds_json


def is_catalog(data) -> bool:
    """Whether *data* is a catalog, without importing the catalog module."""
    module = sys.modules.get("pyswark.core.models.db")
    return module is not None and isinstance(data, module.Db)


def read(path: Path):
    from pyswark.core.models.db import Db
    from pyswark.gluedb import db as gluedb

    if holds_json(path):
        return Db.open(path, format="pjson")
    if not path.exists():
        raise FileNotFoundError(f"catalog not found: {path}")
    # Catalogs written before the class was recorded are GlueDb catalogs.
    return Db.open_saved(path, default=gluedb.Db)


def write(data, path: Path) -> None:
    if not is_catalog(data):
        raise TypeError(f"db format expects Db, got {type(data)}")
    # io.write has already checked whether replacing the file is allowed.
    data.save(path, format="pjson" if holds_json(path) else "db", overwrite=True)
