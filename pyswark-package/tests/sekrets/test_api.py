from pathlib import Path

import pytest
from pyswark.core.io import api as io_api
from pyswark.gluedb import hub as gluedb_hub
from pyswark.sekrets import api, settings

from sekrets.helpers import build_toy_db


@pytest.fixture
def toy_settings(tmp_path):
    db = build_toy_db()
    uri = Path(tmp_path) / "toy-example.pjson"
    io_api.write(db, uri, datahandler="pjson")
    return db, settings.Base.createDynamically({"TEST": uri}, "Settings")


def test_pjson_write_materializes_file_backed_catalog(tmp_path):
    db = build_toy_db()
    catalog = tmp_path / "toy.db"
    io_api.write(db, catalog)
    loaded = io_api.read(catalog)
    pjson = tmp_path / "toy.pjson"

    io_api.write(loaded, pjson, datahandler="pjson")
    restored = io_api.read(pjson)
    loaded.dispose()

    assert set(restored.getNames()) == {"woody", "buzz"}
    restored.dispose()


def test_hub_posts_pjson_catalog_and_extracts_names(toy_settings):
    _, toy = toy_settings
    hub = gluedb_hub.Hub()

    hub.post(toy.TEST.uri, name=toy.TEST.name)
    extracted = hub.extract(toy.TEST.name)

    assert toy.TEST.name in hub.getNames()
    assert set(extracted.getNames()) == {"woody", "buzz"}


def test_post_adds_another_sekret_from_yaml(toy_settings):
    db, _ = toy_settings
    extra = """
---
name: mr_potato_head
sekret: im_a_married_spud
description: Mr. Potato Head - Detachable parts, detachable heart
"""

    db.post(extra)

    assert set(db.getNames()) == {"woody", "buzz", "mr_potato_head"}


def test_acquire_and_extract_return_stored_sekrets(toy_settings):
    db, _ = toy_settings

    woody = db.acquire("woody")
    buzz = db.extract("buzz")

    assert woody.sekret == "theres_a_snake_in_my_boot"
    assert woody.description == "Sheriff Woody - You've got a friend in me"
    assert buzz == {
        "sekret": "to_infinity_and_beyond",
        "description": "Space Ranger - Falling with style",
    }


@pytest.fixture
def mocked_hub(monkeypatch):
    hub = gluedb_hub.Hub()
    hub.post(build_toy_db(), name="TEST")
    monkeypatch.setattr(api, "getHub", lambda: hub)
    return hub


def test_get_with_protocol_extracts_from_that_db(mocked_hub):
    result = api.get("woody", "TEST")

    assert result["sekret"] == "theres_a_snake_in_my_boot"


def test_get_without_protocol_extracts_from_consolidated_hub(mocked_hub):
    result = api.get("buzz")

    assert result["sekret"] == "to_infinity_and_beyond"


def test_get_db_returns_protocol_database(mocked_hub):
    db = api.getDb("TEST")

    assert "woody" in db.getNames()


def test_db_factory_returns_empty_sekrets_db():
    db = api.Db()

    assert db.getNames() == []


def test_sekret_returns_generic_model_class():
    from pyswark.sekrets.models.generic import Sekret

    klass = api.sekret("generic")

    assert (klass.__module__, klass.__name__) == (Sekret.__module__, Sekret.__name__)
