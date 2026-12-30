"""Read and write catalogs stored as SQLite ``.db`` files.

A ``.gluedb`` file may hold either SQLite or a catalog serialized as JSON.
"""

import json
from pathlib import Path

from pyswark.core.models.db import Db, InvalidCatalogError
from pyswark.lib.pydantic import ser_des


def _holds_json(path: Path) -> bool:
    if path.suffix.lower() != ".gluedb" or not path.is_file():
        return False
    with path.open("rb") as fp:
        return fp.read(64).lstrip().startswith(b"{")


def read(path: Path) -> Db:
    from pyswark.gluedb import db as gluedb

    if _holds_json(path):
        try:
            catalog = ser_des.fromDict(json.loads(path.read_text(encoding="utf-8")))
        except (ValueError, TypeError) as exc:
            raise InvalidCatalogError(f"{path} is not a JSON catalog: {exc}") from exc
        if not isinstance(catalog, Db):
            raise InvalidCatalogError(f"{path} holds {type(catalog).__name__}, not a catalog")
        return catalog
    # Catalogs written before the class was recorded are GlueDb catalogs.
    return Db.open_saved(path, default=gluedb.Db)


def write(data, path: Path) -> None:
    if not isinstance(data, Db):
        raise TypeError(f"db format expects Db, got {type(data)}")
    if _holds_json(path):
        from pyswark.core import io

        io.write(data, path, format="pjson", overwrite=True)
        return
    data.save(path)
