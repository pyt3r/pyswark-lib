import sqlite3

import pytest
from pyswark.core import fsspec, io
from pyswark.core.io import CannotOverwrite
from pyswark.core.models import collection
from pyswark.core.models.db import InvalidCatalogError
from pyswark.gluedb import db as gluedb
from pyswark.sekrets import db as sekrets_db
from pyswark.sekrets.models import generic


def _catalog_with(name, payload):
    catalog = gluedb.Db()
    catalog.post(collection.Dict(payload), name=name)
    return catalog


def _names(uri):
    loaded = io.read(uri)
    try:
        return loaded.names()
    finally:
        loaded.close()


def fail(records):
    raise RuntimeError("disk full")


def test_write_then_read_round_trips_records(tmp_path):
    uri = tmp_path / "catalog.db"
    source = _catalog_with("one", {"a": 1})

    io.write(source, uri)
    loaded = io.read(uri)

    assert loaded.names() == ["one"]
    assert loaded.extract("one") == {"a": 1}
    loaded.close()


def test_read_reopens_sekrets_catalog_as_sekrets_db(tmp_path):
    uri = tmp_path / "sekrets.db"
    source = sekrets_db.Db()
    source.post(generic.Sekret(sekret="top-secret"), name="alice")

    io.write(source, uri)
    loaded = io.read(uri)

    assert isinstance(loaded, sekrets_db.Db)
    assert loaded.extract("alice")["sekret"] == "top-secret"
    loaded.close()


def test_write_refuses_to_clobber_without_overwrite(tmp_path):
    uri = tmp_path / "catalog.db"
    io.write(_catalog_with("one", {"a": 1}), uri)

    with pytest.raises(CannotOverwrite, match="catalog.db"):
        io.write(_catalog_with("two", {"b": 2}), uri)

    assert _names(uri) == ["one"]


def test_write_overwrite_replaces_existing_records(tmp_path):
    uri = tmp_path / "catalog.db"
    io.write(_catalog_with("one", {"a": 1}), uri)

    io.write(_catalog_with("two", {"b": 2}), uri, overwrite=True)

    loaded = io.read(uri)
    assert loaded.names() == ["two"]
    assert loaded.extract("two") == {"b": 2}
    loaded.close()


def test_failed_overwrite_keeps_the_existing_catalog(tmp_path):
    uri = tmp_path / "catalog.db"
    io.write(_catalog_with("one", {"a": 1}), uri)

    with pytest.raises(TypeError, match="expects Db"):
        io.write({"not": "a catalog"}, uri, overwrite=True)

    assert uri.exists()
    assert _names(uri) == ["one"]


def test_failed_write_removes_the_partial_catalog(tmp_path, monkeypatch):
    uri = tmp_path / "catalog.db"
    source = gluedb.Db()
    source.post(collection.Dict({"a": 1}), name="one")
    source.post(collection.Dict({"b": 2}), name="two")
    original_post_all = gluedb.Db._storage

    def fail_after_copy(self):
        store = original_post_all(self)
        store.copy_to = fail
        return store

    monkeypatch.setattr(gluedb.Db, "_storage", fail_after_copy)

    with pytest.raises(RuntimeError, match="disk full"):
        io.write(source, uri)

    assert not uri.exists()
    assert list(tmp_path.glob("catalog.db*")) == []


def test_failed_overwrite_does_not_replace_existing_records(tmp_path, monkeypatch):
    uri = tmp_path / "catalog.db"
    io.write(_catalog_with("one", {"a": 1}), uri)
    source = gluedb.Db()
    source.post(collection.Dict({"b": 2}), name="two")
    source.post(collection.Dict({"c": 3}), name="three")
    original_post_all = gluedb.Db._storage

    def fail_after_copy(self):
        store = original_post_all(self)
        store.copy_to = fail
        return store

    monkeypatch.setattr(gluedb.Db, "_storage", fail_after_copy)

    with pytest.raises(RuntimeError, match="disk full"):
        io.write(source, uri, overwrite=True)

    assert _names(uri) == ["one"]
    assert list(tmp_path.glob("catalog.db.tmp*")) == []


def test_overwrite_in_place_keeps_records_on_the_same_path(tmp_path):
    uri = tmp_path / "catalog.db"
    io.write(_catalog_with("one", {"a": 1}), uri)
    loaded = io.read(uri)

    io.write(loaded, uri, overwrite=True)
    loaded.close()

    reopened = io.read(uri)
    assert reopened.names() == ["one"]
    reopened.close()


def test_write_accepts_gluedb_extension(tmp_path):
    uri = tmp_path / "catalog.gluedb"

    io.write(_catalog_with("one", {"a": 1}), uri)

    assert _names(uri) == ["one"]


def test_pyswark_uri_writes_through_the_package_path(tmp_path, monkeypatch):
    uri = "pyswark://demo.db"
    target = tmp_path / "demo.db"
    monkeypatch.setattr(fsspec, "_PACKAGE_ROOT", tmp_path)

    io.write(_catalog_with("one", {"a": 1}), uri)

    assert target.exists()
    loaded = io.read(uri)
    assert loaded.names() == ["one"]
    loaded.close()


@pytest.mark.parametrize("setup", ["no-meta", "unknown-uri"])
def test_read_defaults_to_gluedb_without_a_known_class(tmp_path, setup):
    path = tmp_path / f"{setup}.db"
    if setup == "no-meta":
        gluedb.Db(catalogPath=path).names()
    else:
        io.write(_catalog_with("one", {"a": 1}), path)
        conn = sqlite3.connect(path)
        conn.execute("UPDATE _pyswark_catalog_meta SET model_uri='no.such.Model'")
        conn.commit()
        conn.close()

    with io.read(path) as loaded:
        assert type(loaded) is gluedb.Db


def test_read_rejects_a_file_that_is_not_sqlite(tmp_path):
    path = tmp_path / "corrupt.db"
    path.write_bytes(b"not a sqlite database")

    with pytest.raises(InvalidCatalogError):
        io.read(path)


def test_read_missing_catalog_raises_without_creating_it(tmp_path):
    uri = tmp_path / "missing.db"

    with pytest.raises(FileNotFoundError, match="missing.db"):
        io.read(uri)

    assert not uri.exists()


def test_read_opens_a_json_gluedb_file():
    with io.read("pyswark://data/sma-example.gluedb") as loaded:
        assert type(loaded) is gluedb.Db
        assert loaded.extract("kwargs") == {"window": 60}


def test_overwrite_keeps_a_json_gluedb_file_as_json(tmp_path):
    path = tmp_path / "catalog.gluedb"
    io.write(_catalog_with("one", {"a": 1}), path, format="pjson")

    io.write(_catalog_with("two", {"b": 2}), path, overwrite=True)

    assert io.read(path, format="pjson").names() == ["two"]


def test_read_rejects_a_broken_json_gluedb_file(tmp_path):
    path = tmp_path / "broken.gluedb"
    path.write_text("{oops")

    with pytest.raises(InvalidCatalogError, match="broken.gluedb"):
        io.read(path)
