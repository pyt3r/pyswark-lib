import json

import pytest
import yaml
from pyswark.core import io
from pyswark.core.models import wrap
from pyswark.core.models.db import Db, InvalidCatalogError
from pyswark.gluedb.db import Db as GlueDb
from pyswark.gluedb.models.iomodel import IoModel
from pyswark.lib.pydantic import base
from pyswark.sekrets.db import Db as SecretsDb
from pyswark.sekrets.models import generic

FILES = ["c.db", "c.pjson", "c.json", "c.yaml", "c.gluedb"]


class Ticker(base.BaseModel):
    symbol: str


@pytest.mark.parametrize("filename", FILES)
def test_saved_catalog_reopens(tmp_path, filename):
    path = tmp_path / "nested" / filename
    with Db.open(path) as db:
        db.put(60, name="window")
        db.save()
        db.put([1, 2.5], name="window2")
        db.save()

    with Db.open(path) as db:
        assert db.to_dict() == {"window": 60, "window2": [1, 2.5]}


@pytest.mark.parametrize("filename", ["c.pjson", "c.json", "c.yaml"])
def test_flat_file_changes_wait_for_save(tmp_path, filename):
    with Db.open(tmp_path / filename) as db:
        db.put(1, name="a")

    assert not (tmp_path / filename).exists()


@pytest.mark.parametrize("filename", FILES)
def test_save_copies_to_another_format(tmp_path, filename):
    with Db.open(tmp_path / "source.json") as db:
        db.put({"a": 1}, name="a")
        db.save(tmp_path / filename)
        db.save()

    with Db.open(tmp_path / filename) as copy:
        assert copy.to_dict() == {"a": {"a": 1}}
    assert json.loads((tmp_path / "source.json").read_text()) == {"a": {"a": 1}}


@pytest.mark.parametrize("filename", ["c.db", "c.json"])
def test_save_over_another_file_needs_overwrite(tmp_path, filename):
    Db.from_dict({"old": 1}).save(tmp_path / filename)
    new = Db.from_dict({"new": 2})

    with pytest.raises(io.CannotOverwrite):
        new.save(tmp_path / filename)
    new.save(tmp_path / filename, overwrite=True)

    with Db.open(tmp_path / filename) as db:
        assert db.names() == ["new"]


def test_save_without_a_file_needs_a_path():
    with pytest.raises(ValueError, match="pass a path"):
        Db().save()


def test_plain_formats_store_links_as_uri_entries(tmp_path):
    db = GlueDb.from_dict({"prices": "prices.csv", "window": 60})
    db.save(tmp_path / "c.yaml")

    assert yaml.safe_load((tmp_path / "c.yaml").read_text()) == {
        "prices": {"uri": "prices.csv"},
        "window": 60,
    }
    assert GlueDb.open(tmp_path / "c.yaml").get_model("prices") == IoModel(uri="prices.csv")


@pytest.mark.parametrize("value", [Ticker(symbol="AAPL"), (1, 2), wrap("notes.txt")])
def test_lossy_plain_save_is_refused(tmp_path, value):
    db = GlueDb()
    db.put(value, name="x")

    with pytest.raises(TypeError, match="pjson"):
        db.save(tmp_path / "c.json")
    assert not (tmp_path / "c.json").exists()

    db.save(tmp_path / "c.json", format="pjson")
    assert GlueDb.open(tmp_path / "c.json", format="pjson").names() == ["x"]


def test_default_model_round_trips_through_plain_json(tmp_path):
    db = SecretsDb()
    db.put({"sekret": "s"}, name="alice")
    db.save(tmp_path / "s.json")

    loaded = SecretsDb.open(tmp_path / "s.json")

    assert loaded.get_model("alice") == generic.Sekret(sekret="s")


@pytest.mark.parametrize("filename", ["c.db", "c.pjson"])
def test_open_restores_a_compatible_subclass(tmp_path, filename):
    with SecretsDb.open(tmp_path / filename) as db:
        db.save()

    with Db.open(tmp_path / filename) as db:
        assert type(db) is SecretsDb
    with GlueDb.open(tmp_path / filename) as db:
        assert type(db) is GlueDb


@pytest.mark.parametrize(("filename", "text"), [("c.json", "[1]"), ("c.pjson", "{}")])
def test_open_rejects_a_flat_file_that_is_not_a_catalog(tmp_path, filename, text):
    (tmp_path / filename).write_text(text)

    with pytest.raises(InvalidCatalogError, match=filename):
        Db.open(tmp_path / filename)


def test_io_write_stores_a_catalog_as_plain_json(tmp_path):
    io.write(Db.from_dict({"a": 1}), tmp_path / "c.json")

    assert io.read(tmp_path / "c.json") == {"a": 1}


def test_catalog_read_by_io_saves_back_to_its_file(tmp_path):
    io.write(Db.from_dict({"a": 1}), tmp_path / "c.pjson")
    db = io.read(tmp_path / "c.pjson")
    db.put(2, name="b")
    db.save()

    assert io.read(tmp_path / "c.pjson").names() == ["a", "b"]
