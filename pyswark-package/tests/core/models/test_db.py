import enum
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from pyswark.core.io import api
from pyswark.core.models import body, info, record
from pyswark.core.models.datetime import Datetime
from pyswark.core.models.db import Db, DbSQLModel
from pyswark.lib.pydantic import base
from sqlmodel import Session


class Ticker(base.BaseModel):
    symbol: str
    longName: str
    exchange: str


AAPL = Ticker(symbol="AAPL", longName="Apple Inc.", exchange="NASDAQ")
MSFT = Ticker(symbol="MSFT", longName="Microsoft Corporation", exchange="NASDAQ")
MSFT_SHORT = Ticker(symbol="MSFT", longName="Microsoft Corp.", exchange="NASDAQ")


def sqlite_url(path: Path) -> str:
    return f"sqlite:///{path}"


def post_named(store, symbol: str, long_name: str | None = None):
    ticker = Ticker(
        symbol=symbol,
        longName=long_name or f"{symbol} Inc.",
        exchange="NASDAQ",
    )
    return store.post(ticker, name=symbol)


@pytest.fixture(params=["db", "sql", "connect"], ids=["db", "sql", "connect"])
def store(request):
    if request.param == "db":
        catalog = Db()
        yield catalog
        catalog.dispose()
    elif request.param == "sql":
        catalog = DbSQLModel()
        yield catalog
        catalog.dispose()
    else:
        with DbSQLModel.connect() as catalog:
            yield catalog


@pytest.fixture(params=["sql", "connect"], ids=["sql", "connect"])
def sql_store(request):
    if request.param == "sql":
        catalog = DbSQLModel()
        yield catalog
        catalog.dispose()
    else:
        with DbSQLModel.connect() as catalog:
            yield catalog


@pytest.fixture
def db():
    catalog = Db()
    yield catalog
    catalog.dispose()


def test_post_then_get_by_name_returns_the_body(store):
    store.post(AAPL, name="AAPL")

    retrieved = store.getByName("AAPL")

    assert retrieved.info.name == "AAPL"
    assert retrieved.body.extract() == AAPL


def test_post_body_with_a_name_stores_the_record(store):
    posted = store.post(body.Body(model=AAPL), name="AAPL")

    assert posted.info.name == "AAPL"
    assert store.getByName("AAPL").body.extract() == AAPL


def test_get_by_name_returns_none_for_unknown_name(store):
    assert store.getByName("DOESNOTEXIST") is None


def test_get_all_returns_every_posted_record(store):
    for symbol in ("JPM", "BAC", "WFC"):
        post_named(store, symbol)

    names = {rec.info.name for rec in store.getAll()}

    assert names == {"JPM", "BAC", "WFC"}


def test_delete_by_name_removes_only_that_record(store):
    post_named(store, "JPM")
    post_named(store, "BAC")

    deleted = store.deleteByName("JPM")

    assert deleted is True
    assert store.getByName("JPM") is None
    assert store.getByName("BAC") is not None


def test_delete_returns_false_for_unknown_name(store):
    assert store.deleteByName("DOESNOTEXIST") is False


def test_post_reuses_a_name_after_delete(store):
    store.post(AAPL, name="AAPL")
    store.deleteByName("AAPL")

    store.post(Ticker(symbol="AAPL", longName="Apple", exchange="NASDAQ"), name="AAPL")

    assert store.getByName("AAPL").body.extract().longName == "Apple"


def test_put_creates_a_missing_record(store):
    store.put(AAPL, name="AAPL")

    assert store.getByName("AAPL").body.extract() == AAPL


def test_put_replaces_an_existing_record(store):
    store.post(MSFT, name="MSFT")

    store.put(MSFT_SHORT, name="MSFT")

    retrieved = store.getByName("MSFT")
    assert retrieved.body.extract() == MSFT_SHORT
    assert len(store.getAll()) == 1


def test_put_is_idempotent(store):
    ticker = Ticker(symbol="GOOGL", longName="Alphabet Inc.", exchange="NASDAQ")

    store.put(ticker, name="GOOGL")
    store.put(ticker, name="GOOGL")
    store.put(ticker, name="GOOGL")

    matches = [rec for rec in store.getAll() if rec.info.name == "GOOGL"]
    assert len(matches) == 1
    assert matches[0].body.extract() == ticker


def test_put_leaves_other_records_unchanged(store):
    post_named(store, "META", "Meta Platforms Inc.")
    post_named(store, "NFLX", "Netflix, Inc.")
    post_named(store, "DIS", "The Walt Disney Company")

    store.put(
        Ticker(symbol="NFLX", longName="Netflix Inc.", exchange="NASDAQ"),
        name="NFLX",
    )

    assert store.getByName("NFLX").body.extract().longName == "Netflix Inc."
    assert store.getByName("META").body.extract().longName == "Meta Platforms Inc."
    assert store.getByName("DIS").body.extract().longName == "The Walt Disney Company"
    assert len(store.getAll()) == 3


@pytest.mark.parametrize("payload", ["model", "body"], ids=["model", "body"])
@pytest.mark.parametrize("name", [None, "omitted"], ids=["none", "omitted"])
def test_post_requires_a_name(store, payload, name):
    obj = AAPL if payload == "model" else body.Body(model=AAPL)
    kwargs = {} if name == "omitted" else {"name": None}

    with pytest.raises(ValueError, match="name is required"):
        store.post(obj, **kwargs)


def test_post_rejects_an_unsupported_type(store):
    class UnsupportedType:
        pass

    with pytest.raises(NotImplementedError, match="post\\(\\) not implemented for type"):
        store.post(UnsupportedType(), name="unsupported")


def test_post_record_applies_the_given_name(store):
    rec = record.Record(
        info=info.Info(name="TSLA"),
        body=body.Body(model=Ticker(symbol="TSLA", longName="Tesla Inc.", exchange="NASDAQ")),
    )

    posted = store.post(rec, name="TSLA_CUSTOM", custom_attr="test_value")

    assert posted.info.name == "TSLA_CUSTOM"
    assert store.getByName("TSLA_CUSTOM") is not None


def test_contains_reports_posted_names(store):
    store.post(AAPL, name="AAPL")

    assert "AAPL" in store
    assert "MSFT" not in store


def test_enum_names_are_stored_as_the_member_name(store):
    class Name(enum.Enum):
        AAPL = "apple"

    store.post(AAPL, name=Name.AAPL)

    assert store.getByName(Name.AAPL).info.name == "AAPL"


def test_get_by_id_returns_the_posted_record(sql_store):
    posted = sql_store.post(AAPL, name="AAPL")

    retrieved = sql_store.getById(posted.id)

    assert posted.id is not None
    assert retrieved.info.name == "AAPL"


def test_get_by_id_returns_none_for_unknown_id(sql_store):
    assert sql_store.getById(99999) is None


def test_delete_by_id_removes_the_record(sql_store):
    posted = sql_store.post(AAPL, name="AAPL")

    deleted = sql_store.deleteById(posted.id)

    assert deleted is True
    assert sql_store.getById(posted.id) is None
    assert sql_store.getByName("AAPL") is None


def test_delete_by_id_returns_false_for_unknown_id(sql_store):
    assert sql_store.deleteById(99999) is False


def test_post_all_assigns_ids_and_stores_each_record(sql_store):
    records = [
        record.Record(
            info=info.Info(name=symbol),
            body=body.Body(model=Ticker(symbol=symbol, longName=symbol, exchange="NYSE")),
        )
        for symbol in ("JPM", "BAC", "WFC")
    ]

    posted = sql_store.postAll(records)

    ids = {rec.id for rec in posted}
    assert len(posted) == 3
    assert None not in ids
    assert {rec.info.name for rec in sql_store.getAll()} == {"JPM", "BAC", "WFC"}


def _seed(db, names):
    for name in names:
        db.post(Ticker(symbol=name, longName=name, exchange="NYSE"), name=name)


def test_get_name_list_returns_sorted_names(db):
    _seed(db, ["b", "a", "c"])

    assert db.getNameList() == ["a", "b", "c"]


@pytest.mark.parametrize(
    ("names", "group", "expected"),
    [
        (
            ["etl-2022", "etl-2022-aaa", "etl-2022-bbb", "etl-2023", "unrelated"],
            "etl-2022",
            ["etl-2022", "etl-2022-aaa", "etl-2022-bbb"],
        ),
        (
            ["etl-2022", "etl-2022x", "etl-2022-aaa"],
            "etl-2022",
            ["etl-2022", "etl-2022-aaa"],
        ),
        (["etl-2022"], "missing", []),
        (
            ["etl_2022", "etl_2022-aaa", "etlx2022-aaa", "etl-2022-aaa"],
            "etl_2022",
            ["etl_2022", "etl_2022-aaa"],
        ),
    ],
    ids=["prefix", "no-substring", "unknown-group", "like-metacharacters"],
)
def test_get_name_list_filters_by_group(db, names, group, expected):
    _seed(db, names)

    assert db.getNameList(group) == expected


def test_latest_name_in_group_uses_date_created(db):
    db.post(
        Ticker(symbol="a", longName="a", exchange="NYSE"),
        name="etl-2022-zzz",
        date_created=Datetime("2022-01-01T00:00:00"),
    )
    db.post(
        Ticker(symbol="b", longName="b", exchange="NYSE"),
        name="etl-2022-aaa",
        date_created=Datetime("2022-01-02T00:00:00"),
    )

    assert db.latestNameInGroup("etl-2022") == "etl-2022-aaa"


def test_latest_name_in_group_breaks_ties_by_insertion_order(db):
    _seed(db, ["etl-2022-zzz", "etl-2022-aaa"])

    assert db.latestNameInGroup("etl-2022") == "etl-2022-aaa"


def test_latest_name_in_group_returns_none_when_empty(db):
    assert db.latestNameInGroup("etl-2022") is None

    _seed(db, ["other"])

    assert db.latestNameInGroup("etl-2022") is None


def test_latest_name_in_group_includes_the_group_root(db):
    _seed(db, ["etl-2022"])

    assert db.latestNameInGroup("etl-2022") == "etl-2022"


def test_empty_db_records_are_empty_without_opening_sqlite(db):
    assert db.records == []


def test_records_lists_posted_rows(db):
    db.post(AAPL, name="AAPL")

    assert [rec.info.name for rec in db.records] == ["AAPL"]
    assert db.getNames() == ["AAPL"]


def test_enum_includes_posted_names(db):
    db.post(AAPL, name="AAPL")

    assert db.enum.AAPL.value == "AAPL"


def test_open_catalog_reloads_persisted_rows(tmp_path):
    path = tmp_path / "catalog.db"
    catalog = Db.openCatalog(path)
    catalog.post(AAPL, name="AAPL")
    catalog.dispose()

    loaded = Db.openCatalog(path)

    rec = loaded.getByName("AAPL")
    assert rec.info.name == "AAPL"
    assert rec.body.extract() == AAPL
    loaded.dispose()


def test_connect_returns_self_and_persists_on_exit(tmp_path):
    path = tmp_path / "catalog.db"

    with Db.connect(path) as catalog:
        assert isinstance(catalog, Db)
        catalog.post(AAPL, name="AAPL")

    loaded = Db.openCatalog(path)
    assert loaded.getByName("AAPL").body.extract() == AAPL
    loaded.dispose()


@pytest.mark.parametrize(
    "as_url",
    [
        lambda path: path,
        lambda path: f"file:{path}",
        lambda path: str(path),
    ],
    ids=["path", "file-uri", "string"],
)
def test_connect_opens_a_file_catalog(tmp_path, as_url):
    path = tmp_path / "catalog.db"

    catalog = Db.connect(as_url(path))

    catalog.post(AAPL, name="AAPL")
    assert catalog.getByName("AAPL").body.extract() == AAPL
    catalog.dispose()


def test_connect_sqlite_url_uses_the_engine_override():
    catalog = Db.connect("sqlite:///:memory:")

    catalog.post(AAPL, name="AAPL")

    assert catalog.catalogPath is None
    assert catalog.getByName("AAPL").body.extract() == AAPL
    catalog.dispose()


def test_url_accepts_a_path_object(tmp_path):
    catalog = Db(url=tmp_path / "legacy.db")

    assert catalog.url == str(tmp_path / "legacy.db")


def test_materialize_in_memory_copies_records_without_a_catalog_path(tmp_path):
    catalog = Db.openCatalog(tmp_path / "catalog.db")
    catalog.post(AAPL, name="AAPL")

    copy = catalog.materializeInMemory()

    assert copy.catalogPath is None
    assert copy.getNames() == ["AAPL"]
    assert copy.getByName("AAPL").body.extract() == AAPL
    catalog.dispose()
    copy.dispose()


def test_pjson_write_embeds_records_for_a_file_backed_catalog(tmp_path):
    catalog = Db.openCatalog(tmp_path / "catalog.db")
    catalog.post(AAPL, name="AAPL")
    pjson_path = tmp_path / "export.pjson"

    api.write(catalog, str(pjson_path), datahandler="pjson")
    catalog.dispose()

    payload = json.loads(pjson_path.read_text())
    assert "records" in payload["contents"]
    assert payload["contents"].get("catalogPath") is None

    loaded = api.read(str(pjson_path))
    assert loaded.catalogPath is None
    assert loaded.getNames() == ["AAPL"]
    loaded.dispose()


@pytest.mark.parametrize(
    "records_for",
    [
        lambda rec: [rec],
        lambda rec: [rec.model_dump()],
    ],
    ids=["record", "plain-dict"],
)
def test_constructor_seeds_records(db, records_for):
    posted = db.post(AAPL, name="AAPL")

    seeded = Db(records=records_for(posted))

    assert seeded.getByName("AAPL").body.extract() == AAPL
    seeded.dispose()


def test_constructor_seeds_serialized_records(db):
    db.post(AAPL, name="AAPL")

    seeded = Db(records=db.model_dump()["records"])

    assert seeded.getByName("AAPL").body.extract() == AAPL
    seeded.dispose()


def test_post_all_stores_records(db):
    rec = record.Record(info=info.Info(name="MSFT"), body=body.Body(model=MSFT))

    db.postAll([rec])

    assert db.getNames() == ["MSFT"]


def test_post_all_models_without_names_raise(db):
    with pytest.raises(ValueError, match="name is required"):
        db.postAll([AAPL])


def test_as_sql_model_returns_the_backing_store(db):
    db.post(AAPL, name="AAPL")

    assert db.asSQLModel().getByName("AAPL").body.extract() == AAPL


def test_as_sql_model_copies_records_to_another_engine(db):
    db.post(AAPL, name="AAPL")

    copied = db.asSQLModel("sqlite:///:memory:")

    assert copied.getByName("AAPL").body.extract() == AAPL
    copied.dispose()


def test_as_model_rebuilds_an_in_memory_db():
    sql = DbSQLModel()
    sql.post(AAPL, name="AAPL")

    catalog = sql.asModel()

    assert catalog.getByName("AAPL").body.extract() == AAPL
    sql.dispose()
    catalog.dispose()


def test_sql_connect_persists_after_reopen(tmp_path):
    url = sqlite_url(tmp_path / "catalog.db")
    with DbSQLModel.connect(url) as catalog:
        catalog.post(AAPL, name="AAPL")
        posted = catalog.postAll(
            [
                record.Record(
                    info=info.Info(name="MSFT"),
                    body=body.Body(model=MSFT),
                )
            ]
        )
        assert posted[0].id is not None

    with DbSQLModel.connect(url) as catalog:
        assert catalog.getByName("AAPL").body.extract() == AAPL
        assert catalog.getById(posted[0].id).info.name == "MSFT"
        assert {rec.info.name for rec in catalog.getAll()} == {"AAPL", "MSFT"}


def test_sql_connect_auto_commits_on_success(tmp_path):
    url = sqlite_url(tmp_path / "catalog.db")

    with DbSQLModel.connect(url) as catalog:
        catalog.post(AAPL, name="AAPL")

    with DbSQLModel.connect(url) as catalog:
        assert catalog.getByName("AAPL").body.extract() == AAPL


def test_sql_connect_rolls_back_on_exception(tmp_path):
    url = sqlite_url(tmp_path / "catalog.db")

    with pytest.raises(ValueError, match="Simulated error"):
        with DbSQLModel.connect(url) as catalog:
            catalog.post(AAPL, name="AAPL")
            raise ValueError("Simulated error")

    with DbSQLModel.connect(url) as catalog:
        assert catalog.getByName("AAPL") is None


def test_commit_outside_context_raises(tmp_path):
    catalog = DbSQLModel.connect(sqlite_url(tmp_path / "catalog.db"))
    try:
        with pytest.raises(RuntimeError, match="context manager"):
            catalog.commit()
    finally:
        catalog.dispose()


def test_rollback_outside_context_raises(tmp_path):
    catalog = DbSQLModel.connect(sqlite_url(tmp_path / "catalog.db"))
    try:
        with pytest.raises(RuntimeError, match="context manager"):
            catalog.rollback()
    finally:
        catalog.dispose()


def test_explicit_commit_survives_a_later_rollback(tmp_path):
    url = sqlite_url(tmp_path / "catalog.db")

    with DbSQLModel.connect(url) as catalog:
        catalog.post(AAPL, name="AAPL")
        catalog.commit()
        catalog.post(MSFT, name="MSFT")
        catalog.rollback()

    with DbSQLModel.connect(url) as catalog:
        assert catalog.getByName("AAPL") is not None
        assert catalog.getByName("MSFT") is None


def test_nested_sql_connect_raises(tmp_path):
    catalog = DbSQLModel.connect(sqlite_url(tmp_path / "catalog.db"))
    with catalog:
        with pytest.raises(RuntimeError, match="Already in a context manager"):
            catalog.__enter__()


def test_put_failure_in_context_keeps_the_original_record(tmp_path):
    url = sqlite_url(tmp_path / "catalog.db")
    with DbSQLModel.connect(url) as catalog:
        catalog.post(MSFT, name="MSFT")

    with patch.object(Session, "add", side_effect=RuntimeError("Simulated put error")):
        with pytest.raises(RuntimeError, match="Simulated put error"):
            with DbSQLModel.connect(url) as catalog:
                catalog.put(MSFT_SHORT, name="MSFT")

    with DbSQLModel.connect(url) as catalog:
        assert catalog.getByName("MSFT").body.extract() == MSFT


def test_put_failure_outside_context_keeps_the_original_record(tmp_path):
    url = sqlite_url(tmp_path / "catalog.db")
    catalog = DbSQLModel(url)
    catalog.post(MSFT, name="MSFT")
    catalog.dispose()

    failing = DbSQLModel(url)
    try:
        with patch.object(Session, "add", side_effect=RuntimeError("Simulated put error")):
            with pytest.raises(RuntimeError, match="Simulated put error"):
                failing.put(MSFT_SHORT, name="MSFT")
    finally:
        failing.dispose()

    loaded = DbSQLModel(url)
    try:
        assert loaded.getByName("MSFT").body.extract() == MSFT
    finally:
        loaded.dispose()
