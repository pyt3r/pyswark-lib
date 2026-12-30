"""Read and write catalogs stored as SQLite ``.db`` files."""

from pathlib import Path

from pyswark.core.models.db import Db


def read(path: Path) -> Db:
    from pyswark.gluedb import db as gluedb

    # Catalogs written before the class was recorded are GlueDb catalogs.
    return Db.open_saved(path, default=gluedb.Db)


def write(data, path: Path) -> None:
    if not isinstance(data, Db):
        raise TypeError(f"db format expects Db, got {type(data)}")
    data.save(path)
