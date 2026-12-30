import enum
import json
import sqlite3

import pytest
from pyswark.core import io
from pyswark.core.models import body, info, primitive, record
from pyswark.core.models.db import Db, DuplicateRecordError, InvalidCatalogError
from pyswark.lib.pydantic import base
from sqlalchemy import event
from sqlalchemy.engine import Engine


class Ticker(base.BaseModel):
    symbol: str
    longName: str = ""


class TickerDb(Db):
    allowed_models = (Ticker,)


AAPL = Ticker(symbol="AAPL", longName="Apple Inc.")
MSFT = Ticker(symbol="MSFT", longName="Microsoft Corporation")
MSFT_SHORT = Ticker(symbol="MSFT", longName="Microsoft Corp.")


def _named(name, model=AAPL):
    return record.Record(info=info.Info(name=name), body=body.Body(model=model))


def _seed(db, names):
    db.post_many(_named(name) for name in names)


@pytest.fixture(params=["memory", "file"])
def db(request, tmp_path):
    with Db() if request.param == "memory" else Db.open(tmp_path / "catalog.db") as catalog:
        yield catalog


def test_post_then_get_returns_the_model(db):
    posted = db.post(AAPL, name="AAPL")

    assert db.get("AAPL") == posted
    assert posted.to_model() == AAPL


def test_post_accepts_a_body(db):
    db.post(body.Body(model=AAPL), name="AAPL")

    assert db.get("AAPL").to_model() == AAPL


def test_post_record_applies_the_given_name(db):
    original = _named("old")

    assert db.post(original, name="new").info.name == "new"
    assert original.info.name == "old"


def test_post_records_a_given_creation_time(db):
    posted = db.post(AAPL, name="AAPL", created="2022-01-01")

    assert posted.info.date_created.year == 2022


def test_post_rejects_a_duplicate_name(db):
    db.post(AAPL, name="AAPL")

    with pytest.raises(DuplicateRecordError, match="AAPL"):
        db.post(MSFT, name="AAPL")

    assert db.get("AAPL").to_model() == AAPL


@pytest.mark.parametrize("payload", [AAPL, body.Body(model=AAPL)], ids=["model", "body"])
def test_post_requires_a_name(db, payload):
    with pytest.raises(ValueError, match="name is required"):
        db.post(payload)


def test_post_rejects_an_unsupported_type(db):
    with pytest.raises(TypeError, match="cannot store a value of type object"):
        db.post(object(), name="x")


def test_allowed_models_restricts_what_is_stored():
    catalog = TickerDb()
    catalog.post(AAPL, name="AAPL")

    with pytest.raises(ValueError, match="not an allowed subclass"):
        catalog.post(primitive.Int(1), name="one")


def test_get_returns_none_for_unknown_name(db):
    assert db.get("missing") is None


def test_contains_reports_posted_names(db):
    db.post(AAPL, name="AAPL")

    assert "AAPL" in db
    assert "MSFT" not in db


def test_enum_names_are_stored_as_the_member_name(db):
    class Name(enum.Enum):
        AAPL = "apple"

    db.post(AAPL, name=Name.AAPL)

    assert db.get(Name.AAPL).info.name == "AAPL"


def test_enum_includes_posted_names(db):
    db.post(AAPL, name="AAPL")

    assert db.enum.AAPL.value == "AAPL"


def test_delete_removes_only_that_record(db):
    _seed(db, ["a", "b"])

    assert db.delete("a") is True
    assert db.delete("a") is False
    assert db.names() == ["b"]


def test_put_creates_a_missing_record(db):
    db.put(AAPL, name="AAPL")

    assert db.get("AAPL").to_model() == AAPL


def test_put_updates_in_place(db):
    before = db.post(MSFT, name="MSFT")
    db.post(AAPL, name="AAPL")

    after = db.put(MSFT_SHORT, name="MSFT")

    assert after.to_model() == MSFT_SHORT
    assert after.id == before.id
    assert after.info.date_created == before.info.date_created
    assert after.info.date_modified > before.info.date_modified
    assert db.get("MSFT") == after
    assert db.names() == ["MSFT", "AAPL"]


def test_put_without_a_name_uses_the_record_name(db):
    db.post(MSFT, name="MSFT")

    db.put(_named("MSFT", MSFT_SHORT))

    assert [r.to_model() for r in db.records] == [MSFT_SHORT]


def test_failed_put_keeps_the_original_record(db):
    db.post(MSFT, name="MSFT")

    def fail_late(conn, cursor, statement, *args):
        if statement.startswith("UPDATE infosqlmodel"):
            raise RuntimeError("boom")

    event.listen(Engine, "before_cursor_execute", fail_late)
    try:
        with pytest.raises(RuntimeError, match="boom"):
            db.put(MSFT_SHORT, name="MSFT")
    finally:
        event.remove(Engine, "before_cursor_execute", fail_late)

    assert db.get("MSFT").to_model() == MSFT


def test_post_many_stores_nothing_when_one_record_fails(db):
    with pytest.raises(DuplicateRecordError):
        db.post_many([_named("a"), _named("a")])

    assert db.names() == []


def test_put_many_adds_and_updates(db):
    db.post(MSFT, name="a")

    db.put_many([_named("a", AAPL), _named("b", AAPL)])

    assert [r.to_model() for r in db.records] == [AAPL, AAPL]


def test_merge_copies_records_from_another_catalog(db):
    other = Db()
    _seed(other, ["a", "b"])

    db.merge(other)

    assert db.names() == ["a", "b"]


def test_merge_rejects_other_types(db):
    with pytest.raises(TypeError, match="can only merge"):
        db.merge({})


def test_transaction_commits_on_success(db):
    with db.transaction():
        db.post(AAPL, name="a")
        db.put_many([_named("b")])

    assert db.names() == ["a", "b"]


def test_transaction_rolls_back_on_error(db):
    db.post(MSFT, name="a")

    with pytest.raises(DuplicateRecordError):
        with db.transaction():
            db.put(AAPL, name="a")
            db.post(AAPL, name="b")
            db.post(AAPL, name="a")

    assert db.names() == ["a"]
    assert db.get("a").to_model() == MSFT


def test_names_keep_insertion_order(db):
    _seed(db, ["c", "a", "b"])

    assert db.names() == ["c", "a", "b"]


@pytest.mark.parametrize(
    ("names", "group", "expected"),
    [
        (["etl-b", "etl", "other"], "etl", ["etl-b", "etl"]),
        (["etlx", "etl-a"], "etl", ["etl-a"]),
        (["etl"], "missing", []),
        (["a_b-1", "axb-1"], "a_b", ["a_b-1"]),
    ],
)
def test_names_filter_by_group(db, names, group, expected):
    _seed(db, names)

    assert db.names(group=group) == expected


def test_records_are_empty_for_a_new_catalog(db):
    assert db.records == []


def test_open_reloads_persisted_records(tmp_path):
    path = tmp_path / "nested" / "catalog.db"
    with Db.open(path) as catalog:
        catalog.post(AAPL, name="AAPL")

    with Db.open(str(path)) as loaded:
        assert loaded.get("AAPL").to_model() == AAPL


def test_open_rejects_a_file_that_is_not_sqlite(tmp_path):
    path = tmp_path / "catalog.db"
    path.write_text('{"records": []}')

    with pytest.raises(InvalidCatalogError, match="not a SQLite catalog"):
        Db.open(path)


def test_save_then_open_saved_restores_the_class(tmp_path):
    catalog = TickerDb()
    catalog.post(AAPL, name="AAPL")
    catalog.save(tmp_path / "c.db")

    with Db.open_saved(tmp_path / "c.db") as loaded:
        assert type(loaded) is TickerDb
        assert loaded.names() == ["AAPL"]


def test_to_memory_copies_records(tmp_path):
    with Db.open(tmp_path / "c.db") as catalog:
        catalog.post(AAPL, name="AAPL")
        copy = catalog.to_memory()

    assert copy.catalogPath is None
    assert copy.get("AAPL").to_model() == AAPL


def test_pjson_write_embeds_records_for_a_file_backed_catalog(tmp_path):
    with Db.open(tmp_path / "c.db") as catalog:
        catalog.post(AAPL, name="AAPL")
        io.write(catalog, tmp_path / "export.pjson")

    assert json.loads((tmp_path / "export.pjson").read_text())["contents"]["records"]
    assert io.read(tmp_path / "export.pjson").names() == ["AAPL"]


@pytest.mark.parametrize(
    "form", [lambda r: r, lambda r: r.model_dump(), lambda r: r.toDict()]
)
def test_constructor_seeds_records(form):
    assert Db(records=[form(_named("a"))]).names() == ["a"]


def test_legacy_fields_are_ignored_when_loading():
    legacy = {"url": "", "datahandler": "pjson", "persist": False, "engine_url": ""}

    loaded = Db.fromDict({"model": Db.getUri(), "contents": {**legacy, "records": []}})

    assert set(loaded.model_dump()) == {"catalogPath", "engine_url"}


@pytest.mark.parametrize(
    "copy",
    [
        lambda db: Db(records=db.records),
        lambda db: _bulk(db.records),
    ],
    ids=["seed", "post-many"],
)
def test_bulk_writes_commit_once(db, copy):
    _seed(db, ["a", "b", "c"])
    commits, writes = [], []

    def watch(conn, cursor, statement, *args):
        if statement.startswith("INSERT"):
            writes.append(conn)

    def count(conn):
        if conn in writes:
            commits.append(conn)
            writes.clear()

    event.listen(Engine, "before_cursor_execute", watch)
    event.listen(Engine, "commit", count)
    try:
        copied = copy(db)
    finally:
        event.remove(Engine, "commit", count)
        event.remove(Engine, "before_cursor_execute", watch)

    assert copied.names() == ["a", "b", "c"]
    assert len(commits) == 1


def _bulk(records):
    catalog = Db()
    catalog.post_many(records)
    return catalog


def test_put_many_keeps_the_last_value_for_a_repeated_name(db):
    results = db.put_many([_named("a", AAPL), _named("b"), _named("a", MSFT)])

    assert db.names() == ["a", "b"]
    assert db.get("a").to_model() == MSFT
    assert results[0] == results[2] == db.get("a")


def test_post_many_names_the_duplicate(db):
    _seed(db, ["taken"])

    with pytest.raises(DuplicateRecordError, match="taken"):
        db.post_many([_named("free"), _named("taken")])

    assert db.names() == ["taken"]


def test_to_memory_inside_a_transaction_includes_pending_writes(db):
    with db.transaction():
        db.post(AAPL, name="a")
        copy = db.to_memory()

    assert copy.names() == ["a"]


LEGACY_SCHEMA = """
CREATE TABLE bodysqlmodel (id INTEGER NOT NULL, model VARCHAR NOT NULL,
    contents VARCHAR NOT NULL, version INTEGER, PRIMARY KEY (id));
CREATE TABLE infosqlmodel (id INTEGER NOT NULL, name VARCHAR NOT NULL,
    date_created DATETIME NOT NULL, date_modified DATETIME NOT NULL, PRIMARY KEY (id));
CREATE INDEX ix_infosqlmodel_date_created ON infosqlmodel (date_created);
CREATE INDEX ix_infosqlmodel_date_modified ON infosqlmodel (date_modified);
CREATE UNIQUE INDEX ix_infosqlmodel_name ON infosqlmodel (name);
CREATE TABLE recordsqlmodel (id INTEGER NOT NULL, info_id INTEGER, body_id INTEGER,
    PRIMARY KEY (id), FOREIGN KEY(info_id) REFERENCES infosqlmodel (id),
    FOREIGN KEY(body_id) REFERENCES bodysqlmodel (id));
INSERT INTO infosqlmodel VALUES (5, 'window', '2025-01-02 03:04:05.000000',
    '2025-01-02 03:04:05.000000');
INSERT INTO bodysqlmodel VALUES (7, 'pyswark.core.models.primitive.Int', '{"inputs": 60}', NULL);
INSERT INTO recordsqlmodel VALUES (3, 5, 7);
"""


@pytest.fixture
def legacy_file(tmp_path):
    path = tmp_path / "legacy.db"
    conn = sqlite3.connect(path)
    conn.executescript(LEGACY_SCHEMA)
    conn.close()
    return path


def test_catalog_written_by_sqlmodel_still_opens(legacy_file):
    with Db.open(legacy_file) as catalog:
        found = catalog.get("window")
        updated = catalog.put(primitive.Int(30), name="window")
        added = catalog.post(primitive.Int(1), name="one")

    assert (found.id, found.info.date_created.year, found.to_model().value) == (3, 2025, 60)
    assert updated.id == 3
    assert added.id == 4


@pytest.mark.parametrize(
    ("damage", "message"),
    [
        ("DELETE FROM infosqlmodel", "missing info"),
        ("DELETE FROM bodysqlmodel", "missing body"),
    ],
)
def test_reading_a_damaged_record_reports_the_missing_part(legacy_file, damage, message):
    conn = sqlite3.connect(legacy_file)
    conn.execute(damage)
    conn.commit()
    conn.close()

    with Db.open(legacy_file) as catalog:
        with pytest.raises(ValueError, match=message):
            catalog.records


def test_deprecated_names_still_work(tmp_path):
    with pytest.warns(DeprecationWarning):
        catalog = Db.openCatalog(tmp_path / "c.db")
    with pytest.warns(DeprecationWarning):
        catalog.postAll([_named("g-b"), _named("g-a")])
    with pytest.warns(DeprecationWarning):
        assert catalog.getNames() == ["g-b", "g-a"]
    with pytest.warns(DeprecationWarning):
        assert catalog.getNameList("g") == ["g-a", "g-b"]
    with pytest.warns(DeprecationWarning):
        assert catalog.latestNameInGroup("g") == "g-a"
    with pytest.warns(DeprecationWarning):
        assert len(catalog.getAll()) == 2
    with pytest.warns(DeprecationWarning):
        found = catalog.getByName("g-a")
    with pytest.warns(DeprecationWarning):
        assert found.acquire() == AAPL
    with pytest.warns(DeprecationWarning):
        assert catalog.deleteByName("g-a")
    with pytest.warns(DeprecationWarning):
        catalog.dispose()
    with pytest.warns(DeprecationWarning):
        Db.connect(f"file:{tmp_path / 'c.db'}").close()
