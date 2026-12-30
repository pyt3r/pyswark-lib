import pandas
import pytest
from pyswark.core import io
from pyswark.core.io import CannotOverwrite
from pyswark.core.models import collection, primitive, wrap
from pyswark.core.models.db import DuplicateRecordError
from pyswark.folio.folio import Base, Folio, ModelNotAllowedError, RecordNotFoundError
from pyswark.folio.models.iomodel import IoModel
from pyswark.lib.pydantic import base, ser_des

from folio.helpers import build_db_1, build_db_2


@pytest.fixture
def db_1_uri(tmp_path):
    path = tmp_path / "db_1.db"
    io.write(build_db_1(), path.as_uri())
    return path.as_uri()


@pytest.fixture
def db_2_uri(tmp_path):
    path = tmp_path / "db_2.db"
    io.write(build_db_2(), path.as_uri())
    return path.as_uri()


@pytest.fixture
def stocks_csv(tmp_path):
    path = tmp_path / "stocks.csv"
    frame = pandas.DataFrame({"symbol": ["AAPL", "MSFT"], "price": [150.0, 300.0]})
    frame.to_csv(path, index=True)
    return path, frame


def test_acquire_returns_the_stored_dictionary(db_2_uri):
    db = io.read(db_2_uri)

    record = db.get("d")

    assert record.to_model().extract() == {"g": 7, "h": 8, "i": 9}


def test_base_extract_returns_acquired_contents():
    db = Base()
    db.post(collection.Dict({"a": 1}), name="a")

    assert db.extract("a") == {"a": 1}


def test_extract_returns_inline_record_contents(db_2_uri):
    db = io.read(db_2_uri)

    assert db.extract("c") == {"d": 4, "e": 5, "f": 6}
    assert db.extract("d") == {"g": 7, "h": 8, "i": 9}


def test_post_reads_a_json_file_path_as_a_dictionary(tmp_path):
    json_path = tmp_path / "test_data.json"
    json_path.write_text('{"x": 1, "y": 2}')
    db = Folio()

    db.post(str(json_path), name="json_data")

    assert db.extract("json_data") == {"x": 1, "y": 2}


def test_post_reads_an_iomodel_dict(stocks_csv):
    path, frame = stocks_csv
    db = Folio()

    db.post({"uri": str(path)}, name="stocks")

    pandas.testing.assert_frame_equal(db.extract("stocks"), frame)


def test_json_round_trip_preserves_extracted_record(db_1_uri):
    db = io.read(db_1_uri)

    restored = ser_des.fromJson(db.toJson())

    assert db.extract("a") == restored.extract("a")


def test_json_round_trip_after_reposting_an_acquired_model(db_1_uri):
    db = io.read(db_1_uri)
    obj = db.get("a").to_model()
    db.delete("a")
    db.post(name="a", obj=obj)

    restored = ser_des.fromJson(db.toJson())

    assert db.extract("a") == restored.extract("a")


@pytest.mark.parametrize(
    "posted",
    ["acquire", "body"],
    ids=["acquired-model", "record-body"],
)
def test_post_copies_an_existing_record(db_2_uri, posted):
    db = Folio()
    db.merge(io.read(db_2_uri))
    record = db.get("c")
    obj = record.to_model() if posted == "acquire" else record.body

    db.post(obj, name="c.copy")

    assert db.extract("c.copy") == db.extract("c")


def test_merge_appends_copied_record_names(db_2_uri):
    db = Folio()
    db.merge(io.read(db_2_uri))
    record = db.get("c")

    db.post(record.to_model(), name="c.copy.1")
    db.post(record.body, name="c.copy.2")

    assert db.names() == ["c", "d", "c.copy.1", "c.copy.2"]


def test_merge_rejects_a_non_db():
    db = Folio()

    with pytest.raises(TypeError, match="can only merge type Db"):
        db.merge("not a db")


def test_post_rejects_a_duplicate_name():
    db = Folio()
    db.post(wrap("1"), name="a")

    with pytest.raises(DuplicateRecordError, match="already exists"):
        db.post(wrap("2"), name="a")


def test_put_replaces_an_existing_record(db_2_uri):
    db = io.read(db_2_uri)

    db.put(db.get("d").body, name="c")

    assert db.extract("c") == {"g": 7, "h": 8, "i": 9}


@pytest.mark.parametrize(
    ("name", "obj", "expected"),
    [
        ("integer", primitive.Int("1.0"), 1.0),
        ("float", primitive.Float("1.0"), 1.0),
        ("string", primitive.String("1.0"), "1.0"),
        ("list", collection.List([1, "1", 1.0]), [1, "1", 1.0]),
        (
            "dict",
            collection.Dict(
                [
                    ("1.0", 1.0),
                    (primitive.String("2.0"), primitive.Float("2.0")),
                ]
            ),
            {"1.0": 1.0, "2.0": 2.0},
        ),
        ("a string with spaces!", primitive.String("my string"), "my string"),
    ],
    ids=["int", "float", "string", "list", "dict", "name-with-spaces"],
)
def test_extract_returns_posted_primitive_and_collection_values(name, obj, expected):
    db = Folio()

    db.post(name=name, obj=obj)

    assert db.extract(name) == expected


def test_enum_lookup_matches_a_name_with_spaces():
    db = Folio()
    db.post(name="a string with spaces!", obj=primitive.String("my string"))

    assert db.extract(db.enum.a_string_with_spaces_.value) == "my string"


def test_extract_returns_an_inferred_value():
    db = Folio()
    db.post(name="valid", obj=wrap("1"))

    assert db.extract("valid") == "1"


@pytest.mark.parametrize(
    "value",
    [60, None, "hello", "{", {"window": 60}, {"name": "x"}, ["a.csv", "b.csv"], (1, 2)],
)
def test_plain_values_are_stored_inline(value):
    db = Folio()

    db.post(value, name="value")

    assert db.extract("value") == value


def test_write_saves_dataframe_back_to_csv(tmp_path):
    uri = str(tmp_path / "mydata.csv")
    original = pandas.DataFrame({"a": [1, 2, 3]})
    original.to_csv(uri)
    db = Folio()
    db.post(IoModel(uri=uri), name="mydata")
    loaded = db.extract("mydata")
    loaded["x"] = [4, 5, 6]

    with pytest.raises(CannotOverwrite):
        db.write(loaded, "mydata")
    db.write(loaded, "mydata", overwrite=True)

    pandas.testing.assert_frame_equal(db.extract("mydata"), loaded)


def test_post_iomodel_extracts_csv_contents(stocks_csv):
    path, frame = stocks_csv
    db = Folio()

    record = db.post(IoModel(uri=path), name="stocks")

    assert record.info.name == "stocks"
    iomodel = db.get("stocks").body.extract()
    assert isinstance(iomodel, IoModel)
    pandas.testing.assert_frame_equal(iomodel.read(), frame)


def test_post_path_extracts_csv_contents(tmp_path):
    path = tmp_path / "stocks2.csv"
    frame = pandas.DataFrame({"symbol": ["GOOGL"], "price": [2500.0]})
    frame.to_csv(path, index=True)
    db = Folio()

    db.post(path, name="stocks2")

    pandas.testing.assert_frame_equal(db.extract("stocks2"), frame)


def test_post_uri_extracts_csv_contents(stocks_csv):
    path, frame = stocks_csv
    db = Folio()

    db.post(path.as_uri(), name="stocks")

    pandas.testing.assert_frame_equal(db.extract("stocks"), frame)


@pytest.mark.parametrize(
    ("name", "obj", "expected"),
    [
        ("answer", primitive.Int(42), 42),
        ("pi", primitive.Float(3.14), 3.14),
        ("greeting", primitive.String("hello"), "hello"),
        ("enabled", primitive.Bool(True), True),
        ("numbers", collection.List([1, 2, 3]), [1, 2, 3]),
        ("config", collection.Dict({"a": 1, "b": 2}), {"a": 1, "b": 2}),
    ],
    ids=["int", "float", "string", "bool", "list", "dict"],
)
def test_get_by_name_returns_posted_typed_values(name, obj, expected):
    db = Folio()

    db.post(obj, name=name)

    assert db.get(name).body.extract().extract() == expected


def test_post_rejects_a_disallowed_type():
    class Other:
        pass

    db = Folio()

    with pytest.raises(TypeError, match="cannot store"):
        db.post(Other(), name="test")


def test_delete_allows_reposting_the_same_name():
    db = Folio()
    db.post(primitive.String("original"), name="value")

    deleted = db.delete("value")

    assert deleted is True
    assert db.get("value") is None

    db.post(primitive.String("updated"), name="value")

    assert db.get("value").body.extract().extract() == "updated"


@pytest.mark.parametrize(
    "call",
    [
        lambda db: db.extract("missing"),
        lambda db: db.get_model("missing"),
        lambda db: db.write(1, "missing"),
    ],
    ids=["extract", "get-model", "write"],
)
def test_unknown_name_raises_record_not_found(call):
    with pytest.raises(RecordNotFoundError, match="missing"):
        call(Folio())


def test_write_rejects_an_inline_record():
    with pytest.raises(TypeError, match="inline"):
        build_db_1().write({"a": 2}, "a")


def test_post_takes_the_name_from_an_iomodel_dict():
    db = Folio()

    db.post({"name": "prices", "uri": "prices.csv"})

    assert db.get_model("prices").uri == "prices.csv"


def test_explicit_name_wins_over_a_derived_one():
    db = Folio()

    db.post({"name": "derived", "uri": "prices.csv"}, name="given")

    assert db.names() == ["given"]


def test_deprecated_names_still_work(tmp_path):
    db = Folio()
    db.post(tmp_path / "out.json", name="out")

    with pytest.warns(DeprecationWarning, match="write"):
        db.load({"a": 1}, "out")
    with pytest.warns(DeprecationWarning, match="get_model"):
        assert isinstance(db.acquire("out"), IoModel)
    assert db.extract("out") == {"a": 1}


class Ticker(base.BaseModel):
    symbol: str


class Tickers(Base):
    allowed_models = Ticker
    default_model = Ticker

    def default_name(self, obj):
        return obj["symbol"]

    def resolve_name(self, name):
        return name.upper()

    def extract_value(self, model):
        return model.symbol


class FromText(Tickers):
    def to_model(self, obj):
        return Ticker(symbol=obj)

    def default_name(self, obj):
        return obj


def test_subclass_hooks_shape_writes_and_reads():
    tickers = Tickers()

    tickers.post("symbol: aapl")

    assert tickers.names() == ["AAPL"]
    assert "aapl" in tickers
    assert tickers.extract("aapl") == "aapl"
    assert tickers.query(where={"name": "aapl"}).total == 1
    assert tickers.delete("aapl")


def test_custom_conversion_is_still_checked():
    class Loose(Tickers):
        def to_model(self, obj):
            return wrap(1)

    custom = FromText()
    custom.post("msft")

    assert custom.extract("msft") == "msft"
    with pytest.raises(ModelNotAllowedError):
        Loose().post("x", name="x")


@pytest.mark.parametrize(
    "settings",
    [
        {"allowed_models": int},
        {"allowed_models": "Ticker"},
        {"default_model": dict},
        {"allowed_models": Ticker, "default_model": IoModel},
    ],
)
def test_invalid_settings_fail_when_the_class_is_defined(settings):
    with pytest.raises(TypeError, match="Bad"):
        type("Bad", (Base,), {"__module__": __name__, **settings})
