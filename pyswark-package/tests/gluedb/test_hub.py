import pandas
import pytest
from pyswark.core import io
from pyswark.core.models import collection
from pyswark.gluedb import hub as hub_module
from pyswark.gluedb.db import RecordNotFoundError
from pyswark.lib.pydantic import base, ser_des

from gluedb.helpers import build_db_1, build_db_2, build_hub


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


def test_to_db_consolidates_every_hub_record(hub_uri):
    hub = io.read(hub_uri)

    db = hub.toDb()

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


def test_post_to_db_persists_to_the_uri(uri_backed_hub):
    hub, db_uri = uri_backed_hub

    record = hub.postToDb(collection.Dict({"persisted": 42}), "db_1", name="persisted_entry")

    assert record.info.name == "persisted_entry"
    stored = io.read(db_uri)
    assert "persisted_entry" in stored.names()
    assert stored.extract("persisted_entry") == {"persisted": 42}


def test_post_to_db_reads_a_name_from_a_plain_dict():
    hub = build_hub()

    record = hub.postToDb({"name": "from_dict", "uri": "file:///tmp/x"}, "db_1")

    assert record.info.name == "from_dict"


def test_post_to_db_requires_a_name():
    hub = build_hub()

    with pytest.raises(ValueError, match="name"):
        hub.postToDb(collection.Dict({"x": 1}), "db_1")


class NamedValue(base.BaseModel):
    name: str = "from_obj"
    x: int = 1


def test_post_to_db_takes_the_name_from_the_object():
    hub = build_hub()

    record = hub.postToDb(NamedValue(), "db_1")

    assert record.info.name == "from_obj"
    assert hub.extractFromDb("db_1", "from_obj").x == 1


def test_post_to_db_updates_an_inline_database():
    hub = build_hub()

    hub.postToDb(collection.Dict({"x": 1}), "db_1", name="inline_entry")

    assert hub.extractFromDb("db_1", "inline_entry") == {"x": 1}


def test_get_from_db_matches_the_underlying_record():
    hub = build_hub()

    assert hub.getFromDb("db_1", "a").info.name == hub.extract("db_1").get("a").info.name


def test_extract_from_db_matches_the_underlying_record():
    hub = build_hub()

    assert hub.extractFromDb("db_1", "a") == hub.extract("db_1").extract("a")


def test_acquire_from_db_matches_the_underlying_record():
    hub = build_hub()

    assert type(hub.acquireFromDb("db_1", "a")) is type(hub.extract("db_1").get_model("a"))


def test_put_to_db_persists_to_the_uri(uri_backed_hub):
    hub, db_uri = uri_backed_hub

    hub.putToDb(collection.Dict({"a": 100}), "db_1", name="a")

    assert io.read(db_uri).extract("a") == {"a": 100}


def test_put_to_db_reads_a_name_from_a_plain_dict():
    hub = build_hub()

    record = hub.putToDb({"name": "a", "uri": "file:///tmp/x"}, "db_1")

    assert record.to_model().uri == "file:///tmp/x"


def test_put_to_db_requires_a_name():
    hub = build_hub()

    with pytest.raises(ValueError, match="name"):
        hub.putToDb(collection.Dict({"x": 1}), "db_1")


def test_put_to_db_takes_the_name_from_the_object():
    hub = build_hub()

    hub.putToDb(NamedValue(x=100), "db_1")

    assert hub.extractFromDb("db_1", "from_obj").x == 100


def test_put_to_db_updates_an_inline_database():
    hub = build_hub()

    hub.putToDb(collection.Dict({"a": 100}), "db_1", name="a")

    assert hub.extractFromDb("db_1", "a") == {"a": 100}


def test_merge_to_db_updates_an_inline_database():
    hub = build_hub()

    hub.mergeToDb(build_db_2(), "db_1")

    assert hub.extract("db_1").names() == ["a", "b", "c", "d"]


def test_delete_from_db_updates_an_inline_database():
    hub = build_hub()

    deleted = hub.deleteFromDb("db_1", "b")

    assert deleted is True
    assert "b" not in hub.extract("db_1").names()


def test_delete_from_db_persists_to_the_uri(uri_backed_hub):
    hub, db_uri = uri_backed_hub

    deleted = hub.deleteFromDb("db_1", "b")

    assert deleted is True
    assert "b" not in io.read(db_uri).names()


def test_delete_from_db_returns_false_for_a_missing_record():
    hub = build_hub()

    assert hub.deleteFromDb("db_1", "nonexistent") is False


def test_merge_to_db_persists_to_the_uri(tmp_path):
    db_uri = (tmp_path / "db_merged.db").as_uri()
    io.write(build_db_1(), db_uri)
    hub = hub_module.Hub()
    hub.post(db_uri, name="db_main")

    hub.mergeToDb(build_db_2(), "db_main")

    assert sorted(io.read(db_uri).names()) == ["a", "b", "c", "d"]


def test_write_writes_a_database_to_the_hub_uri(tmp_path):
    path = tmp_path / "loaded.pjson"
    hub = hub_module.Hub()
    hub.post(path.as_uri(), name="db_1")

    hub.write(build_db_1(), name="db_1")

    assert io.read(path.as_uri()).names() == ["a", "b"]


def test_post_to_db_persists_an_in_memory_uri(tmp_path):
    path = tmp_path / "db_1.pjson"
    io.write(build_db_1(), path.as_uri())
    hub = hub_module.Hub()
    hub.post(path.as_uri(), name="db_1")

    hub.postToDb(collection.Dict({"persisted": 42}), "db_1", name="persisted_entry")

    assert io.read(path.as_uri()).extract("persisted_entry") == {"persisted": 42}


def test_get_from_db_rejects_a_non_database_entry(tmp_path):
    csv_path = tmp_path / "rows.csv"
    pandas.DataFrame({"a": [1]}).to_csv(csv_path, index=False)
    hub = hub_module.Hub()
    hub.post(csv_path.as_uri(), name="rows")

    with pytest.raises(TypeError, match="Expected Db from hub entry"):
        hub.getFromDb("rows", "a")


def test_write_rejects_a_non_db():
    hub = hub_module.Hub()

    with pytest.raises(TypeError, match="Expected type"):
        hub.write("not-a-db", name="bad")


def test_merge_to_db_rejects_a_non_db():
    hub = build_hub()

    with pytest.raises(TypeError, match="mergeToDb expects otherDb to be a GlueDb"):
        hub.mergeToDb("not-a-db", "db_1")


def test_extract_rejects_a_hub_entry_that_is_not_a_database(tmp_path):
    csv_path = tmp_path / "rows.csv"
    pandas.DataFrame({"a": [1]}).to_csv(csv_path, index=False)
    hub = hub_module.Hub()
    hub.post(csv_path.as_uri(), name="rows")

    with pytest.raises(TypeError, match="Expected type"):
        hub.extract("rows")


def test_unknown_hub_entry_raises_record_not_found():
    with pytest.raises(RecordNotFoundError, match="missing"):
        build_hub().getFromDb("missing", "a")
