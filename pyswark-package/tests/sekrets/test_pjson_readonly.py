import os
import stat

from pyswark.core.io import api as io_api
from pyswark.gluedb import hub as gluedb_hub
from pyswark.sekrets import db as sekrets_db
from pyswark.sekrets.models import generic as generic_model


def test_extract_from_db_works_on_read_only_dir(tmp_path):
    db = sekrets_db.Db()
    db.post(
        generic_model.Sekret(sekret="top-secret", description="test"),
        name="alice",
    )
    uri = tmp_path / "TEST.pjson"
    io_api.write(db, uri, datahandler="pjson")
    os.chmod(tmp_path, stat.S_IRUSR | stat.S_IXUSR)

    try:
        hub = gluedb_hub.Hub()
        hub.post(str(uri), name="TEST")
        sekret = hub.extractFromDb("TEST", "alice")
    finally:
        os.chmod(tmp_path, stat.S_IRWXU)

    assert sekret["sekret"] == "top-secret"
