import pandas
import pytest
from pyswark.core import io
from pyswark.folio import hub as hub_module
from pyswark.folio.folio import Folio, RecordNotFoundError
from pyswark.lib.pydantic import ser_des

from folio.helpers import build_db_1, build_db_2, build_hub


@pytest.fixture
def hub_uri(tmp_path):
    path = tmp_path / "hub.db"
    io.write(build_hub(), path.as_uri())
    return path.as_uri()


@pytest.fixture
def uri_backed_hub(tmp_path):
    db_uri = (tmp_path / "db_1.db").as_uri()
    io.write(build_db_1(), db_uri)
    hub = hub_module.Hub()
    hub.post(db_uri, name="db_1")
    return hub, db_uri


def test_extract_returns_a_database_from_a_saved_hub(hub_uri):
    hub = io.read(hub_uri)

    db = hub.extract("db_2")

    assert db.extract("c") == {"d": 4, "e": 5, "f": 6}


def test_combined_consolidates_every_hub_record(hub_uri):
    hub = io.read(hub_uri)

    db = hub.combined()

    assert db.names() == ["a", "b", "c", "d"]


def test_json_round_trip_preserves_hub_names(hub_uri):
    hub = io.read(hub_uri)

    restored = ser_des.fromJson(hub.toJson())

    assert hub.names() == restored.names()


def test_post_copies_a_database_into_the_hub():
    hub = hub_module.Hub()
    hub.merge(build_hub())
    record = hub.get("db_2")

    hub.post(name="db_2.copy", obj=record.body)

    assert hub.names() == ["db_1", "db_2", "db_2.copy"]
    assert hub.extract("db_2").toDict() == hub.extract("db_2.copy").toDict()


def test_put_replaces_a_database_in_the_hub():
    hub = build_hub()

    hub.put(name="db_2", obj=hub.get("db_1").body)

    assert hub.extract("db_2").names() == ["a", "b"]


@pytest.fixture(params=["inline", "db", "pjson", "json", "yaml"])
def stored(request, tmp_path):
    """A hub holding one catalog, and a function that reads what was saved."""
    hub = hub_module.Hub()
    if request.param == "inline":
        hub.post(build_db_1(), name="main")

        def saved():
            return hub.get_model("main").names()
    else:
        path = tmp_path / f"main.{request.param}"
        build_db_1().save(path)
        hub.post(path, name="main")

        def saved():
            with Folio.open(path) as catalog:
                return catalog.names()

    with hub:
        yield hub, saved


def test_edit_saves_changes_on_success(stored):
    hub, saved = stored

    with hub.edit("main") as catalog:
        catalog.post(1, name="c")
        catalog.delete("a")

    assert saved() == ["b", "c"]
    assert hub.extract("main").names() == ["b", "c"]


def test_failed_edit_discards_changes(stored):
    hub, saved = stored

    with pytest.raises(RuntimeError):
        with hub.edit("main") as catalog:
            catalog.post(1, name="c")
            raise RuntimeError

    assert saved() == ["a", "b"]
    assert hub.extract("main").names() == ["a", "b"]


def test_extract_reuses_an_opened_catalog(stored):
    hub, _ = stored

    assert hub.extract("main") is hub.extract("main")


def test_extract_reopens_a_catalog_the_caller_closed(stored):
    hub, _ = stored
    hub.extract("main").close()

    assert hub.extract("main").names() == ["a", "b"]


def test_close_releases_opened_catalogs(stored):
    hub, _ = stored
    catalog = hub.extract("main")

    hub.close()

    assert catalog._store is None


@pytest.mark.parametrize("filename", ["c.db", "c.pjson", "c.json"])
def test_extract_reloads_a_changed_file(tmp_path, filename):
    path = tmp_path / filename
    build_db_1().save(path)
    with hub_module.Hub() as hub:
        hub.post(path, name="main")
        hub.extract("main")

        build_db_2().save(path, overwrite=True)

        assert hub.extract("main").names() == ["c", "d"]


def test_edit_saves_a_flat_file_once(tmp_path, monkeypatch):
    path = tmp_path / "c.pjson"
    build_db_1().save(path)
    hub = hub_module.Hub()
    hub.post(path, name="main")
    writes = []
    original = io.write
    monkeypatch.setattr(io, "write", lambda *a, **kw: (writes.append(a), original(*a, **kw)))

    with hub.edit("main") as catalog:
        catalog.post(1, name="c")
        catalog.post(2, name="d")

    assert len(writes) == 1


def test_write_saves_a_database_to_the_hub_uri(tmp_path):
    path = tmp_path / "loaded.pjson"
    hub = hub_module.Hub()
    hub.post(path.as_uri(), name="db_1")

    hub.write(build_db_1(), name="db_1")

    assert io.read(path.as_uri()).names() == ["a", "b"]


def test_write_rejects_a_non_db():
    with pytest.raises(TypeError, match="Expected type"):
        hub_module.Hub().write("not-a-db", name="bad")


def test_extract_rejects_a_hub_entry_that_is_not_a_database(tmp_path):
    csv_path = tmp_path / "rows.csv"
    pandas.DataFrame({"a": [1]}).to_csv(csv_path, index=False)
    hub = hub_module.Hub()
    hub.post(csv_path.as_uri(), name="rows")

    with pytest.raises(TypeError, match="Expected type"):
        hub.extract("rows")


def test_unknown_hub_entry_raises_record_not_found():
    with pytest.raises(RecordNotFoundError, match="missing"):
        build_hub().extract("missing")


def test_to_db_is_a_deprecated_alias():
    with pytest.warns(DeprecationWarning, match="combined"):
        assert build_hub().toDb().names() == ["a", "b", "c", "d"]
