import sqlite3

import pytest
from pyswark.core.io import api
from pyswark.core.io.base import CannotOverwrite
from pyswark.core.io.db_catalog import resolve_catalog_class
from pyswark.core.models import collection
from pyswark.gluedb import db as gluedb
from pyswark.sekrets import db as sekrets_db
from pyswark.sekrets.models import generic


def _catalog_with(name, payload):
    catalog = gluedb.Db()
    catalog.post(collection.Dict(payload), name=name)
    return catalog


def _names(uri):
    loaded = api.read(uri)
    try:
        return loaded.getNames()
    finally:
        loaded.dispose()


def test_write_then_read_round_trips_records(tmp_path):
    uri = tmp_path / "catalog.db"
    source = _catalog_with("one", {"a": 1})

    api.write(source, uri)
    loaded = api.read(uri)

    assert loaded.getNames() == ["one"]
    assert loaded.extract("one") == {"a": 1}
    loaded.dispose()


def test_read_reopens_sekrets_catalog_as_sekrets_db(tmp_path):
    uri = tmp_path / "sekrets.db"
    source = sekrets_db.Db()
    source.post(generic.Sekret(sekret="top-secret"), name="alice")

    api.write(source, uri)
    loaded = api.read(uri)

    assert isinstance(loaded, sekrets_db.Db)
    assert loaded.extract("alice")["sekret"] == "top-secret"
    loaded.dispose()


def test_write_refuses_to_clobber_without_overwrite(tmp_path):
    uri = tmp_path / "catalog.db"
    api.write(_catalog_with("one", {"a": 1}), uri)

    with pytest.raises(CannotOverwrite, match="catalog.db"):
        api.write(_catalog_with("two", {"b": 2}), uri)

    assert _names(uri) == ["one"]


def test_write_overwrite_replaces_existing_records(tmp_path):
    uri = tmp_path / "catalog.db"
    api.write(_catalog_with("one", {"a": 1}), uri)

    api.write(_catalog_with("two", {"b": 2}), uri, overwrite=True)

    loaded = api.read(uri)
    assert loaded.getNames() == ["two"]
    assert loaded.extract("two") == {"b": 2}
    loaded.dispose()


def test_failed_overwrite_keeps_the_existing_catalog(tmp_path):
    uri = tmp_path / "catalog.db"
    api.write(_catalog_with("one", {"a": 1}), uri)

    with pytest.raises(TypeError, match="expects Db"):
        api.write({"not": "a catalog"}, uri, overwrite=True)

    assert uri.exists()
    assert _names(uri) == ["one"]


def test_failed_write_removes_the_partial_catalog(tmp_path, monkeypatch):
    uri = tmp_path / "catalog.db"
    source = gluedb.Db()
    source.post(collection.Dict({"a": 1}), name="one")
    source.post(collection.Dict({"b": 2}), name="two")
    original_put = gluedb.Db.put
    calls = {"n": 0}

    def fail_on_second_put(self, obj, name=None):
        calls["n"] += 1
        if calls["n"] > 1:
            raise RuntimeError("disk full")
        return original_put(self, obj, name=name)

    monkeypatch.setattr(gluedb.Db, "put", fail_on_second_put)

    with pytest.raises(RuntimeError, match="disk full"):
        api.write(source, uri)

    assert not uri.exists()
    assert list(tmp_path.glob("catalog.db*")) == []


def test_failed_overwrite_does_not_replace_existing_records(tmp_path, monkeypatch):
    uri = tmp_path / "catalog.db"
    api.write(_catalog_with("one", {"a": 1}), uri)
    source = gluedb.Db()
    source.post(collection.Dict({"b": 2}), name="two")
    source.post(collection.Dict({"c": 3}), name="three")
    original_put = gluedb.Db.put
    calls = {"n": 0}

    def fail_on_second_put(self, obj, name=None):
        calls["n"] += 1
        if calls["n"] > 1:
            raise RuntimeError("disk full")
        return original_put(self, obj, name=name)

    monkeypatch.setattr(gluedb.Db, "put", fail_on_second_put)

    with pytest.raises(RuntimeError, match="disk full"):
        api.write(source, uri, overwrite=True)

    assert _names(uri) == ["one"]
    assert list(tmp_path.glob("catalog.db.tmp*")) == []


def test_overwrite_in_place_keeps_records_on_the_same_path(tmp_path):
    uri = tmp_path / "catalog.db"
    api.write(_catalog_with("one", {"a": 1}), uri)
    loaded = api.read(uri)

    api.write(loaded, uri, overwrite=True)
    loaded.dispose()

    reopened = api.read(uri)
    assert reopened.getNames() == ["one"]
    reopened.dispose()


def test_write_accepts_gluedb_extension(tmp_path):
    uri = tmp_path / "catalog.gluedb"

    api.write(_catalog_with("one", {"a": 1}), uri)

    assert _names(uri) == ["one"]


def test_pyswark_uri_writes_through_the_package_path(tmp_path, monkeypatch):
    uri = "pyswark://catalogs/demo.db"
    target = tmp_path / "demo.db"
    monkeypatch.setattr(
        "pyswark.core.fsspec.fix.Pyswark.getPath",
        lambda self: target,
    )

    api.write(_catalog_with("one", {"a": 1}), uri)

    assert target.exists()
    loaded = api.read(uri)
    assert loaded.getNames() == ["one"]
    loaded.dispose()


@pytest.mark.parametrize(
    "setup",
    ["missing", "no-meta", "unknown-uri", "corrupt"],
)
def test_resolve_catalog_class_defaults_to_gluedb(tmp_path, setup):
    path = tmp_path / f"{setup}.db"
    if setup == "no-meta":
        conn = sqlite3.connect(path)
        conn.execute("CREATE TABLE t (x INTEGER)")
        conn.commit()
        conn.close()
    elif setup == "unknown-uri":
        api.write(_catalog_with("one", {"a": 1}), path)
        conn = sqlite3.connect(path)
        conn.execute("UPDATE _pyswark_catalog_meta SET model_uri='no.such.Model'")
        conn.commit()
        conn.close()
    elif setup == "corrupt":
        path.write_bytes(b"not a sqlite database")

    assert resolve_catalog_class(path) is gluedb.Db
