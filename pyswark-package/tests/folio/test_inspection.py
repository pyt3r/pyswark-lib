import enum
import hashlib

import pytest
from pydantic import ValidationError
from pyswark.core import io
from pyswark.folio import (
    Base,
    CatalogCheckError,
    ChecksumMismatchError,
    Folio,
    Hub,
    IoModel,
    RecordInfo,
    RecordNotFoundError,
)
from pyswark.lib.pydantic import base

FORMATS = ["c.db", "c.pjson", "c.json", "c.yaml"]


class Ticker(base.BaseModel):
    symbol: str


class Names(enum.Enum):
    prices = 1


class Analysis(Folio):
    required = {Names.prices: IoModel, "analysis": dict}


@pytest.fixture
def data(tmp_path):
    path = tmp_path / "prices.json"
    path.write_text("[1, 2]")
    return path


# -- info


def test_info_describes_a_link_without_reading_it(tmp_path):
    uri = str(tmp_path / "absent.csv.gz")
    folio = Folio()
    record = folio.post(
        IoModel(uri=uri, metadata={"source": "demo"}, transport={"token": "hunter2"}),
        name="prices",
    )

    info = folio.info("prices")

    assert info == RecordInfo(
        name="prices",
        kind="link",
        type="IoModel",
        uri=uri,
        format="csv.gz",
        metadata={"source": "demo"},
        created=record.info.date_created,
        modified=record.info.date_modified,
    )
    assert "hunter2" not in str(info) + repr(info)
    assert "Metadata:  source=demo" in str(info)


@pytest.mark.parametrize(
    ("value", "expected"),
    [({"token": "hunter2"}, "dict"), (None, "None"), (Ticker(symbol="hunter2"), "Ticker")],
)
def test_info_omits_inline_contents(value, expected):
    folio = Folio()
    folio.post(value, name="value")

    info = folio.info("value")

    assert (info.kind, info.type, info.uri) == ("inline", expected, None)
    assert "hunter2" not in str(info) + repr(info)


def test_info_hides_legacy_inline_text():
    folio = Folio()
    folio.post(IoModel(uri="token: hunter2", format="string"), name="value")

    assert folio.info("value").uri is None


@pytest.mark.parametrize(
    ("link", "expected"),
    [
        (IoModel(uri="blob", format="yml"), "yaml"),
        (IoModel(uri="python://json.dumps"), "python"),
        (IoModel(uri="https://example.com/"), "text"),
        (IoModel(uri="blob"), None),
    ],
)
def test_info_resolves_the_format(link, expected):
    folio = Folio()
    folio.post(link, name="value")

    assert folio.info("value").format == expected


@pytest.mark.parametrize("filename", FORMATS)
def test_info_timestamps_follow_the_file_format(tmp_path, filename):
    with Folio.open(tmp_path / filename) as folio:
        folio.post(60, name="window")
        info = folio.info("window")

    dated = filename in ("c.db", "c.pjson")
    assert (info.created is not None) is dated
    assert (info.modified is not None) is dated


def test_info_of_unknown_record_raises():
    with pytest.raises(RecordNotFoundError):
        Folio().info("missing")


# -- required records


def test_check_lists_every_problem():
    with pytest.raises(CatalogCheckError) as caught:
        Analysis().check()

    assert caught.value.problems == ("record 'prices' is missing", "record 'analysis' is missing")


def test_check_passes_once_filled():
    folio = Analysis()
    folio.post("prices.csv", name="prices")
    folio.post({"window": 60}, name="analysis")
    folio.post(1, name="extra")

    folio.check()


def test_writes_enforce_required_types():
    folio = Analysis()

    with pytest.raises(CatalogCheckError, match="should be dict, got int"):
        folio.put(60, name="analysis")
    with pytest.raises(CatalogCheckError, match="should be IoModel, got str"):
        folio.post("not a link", name=Names.prices)

    assert folio.names() == []


def test_check_reports_mistyped_records_loaded_from_a_file(tmp_path):
    path = tmp_path / "c.yaml"
    path.write_text("prices: 3\n")

    with Analysis.open(path) as folio, pytest.raises(CatalogCheckError) as caught:
        folio.check()

    assert caught.value.problems == (
        "record 'prices' should be IoModel, got int",
        "record 'analysis' is missing",
    )


def test_check_accepts_an_explicit_mapping():
    folio = Folio.from_dict({"window": 60, "flag": True})

    folio.check({"window": (int, float), "flag": object})
    with pytest.raises(ValueError, match="should be int, got bool"):
        folio.check({"flag": int})


def test_required_names_go_through_resolve_name():
    class Upper(Base):
        required = {"main": Ticker}

        def resolve_name(self, name):
            return name.upper()

    folio = Upper()
    with pytest.raises(CatalogCheckError):
        folio.put(1, name="main")
    folio.put(Ticker(symbol="JPM"), name="Main")
    folio.check()


@pytest.mark.parametrize("required", [["prices"], {"prices": "dict"}, {1: dict}])
def test_invalid_required_declaration_fails_early(required):
    with pytest.raises(TypeError, match="Bad.required"):
        type("Bad", (Base,), {"__module__": __name__, "required": required})


# -- metadata and checksums


def test_pin_stores_the_file_digest(data):
    folio = Folio()
    folio.post(data, name="prices")

    record = folio.pin("prices")

    expected = "sha256:" + hashlib.sha256(data.read_bytes()).hexdigest()
    assert record.to_model().checksum == expected
    assert folio.info("prices").checksum == expected
    folio.verify()
    folio.verify("prices")


@pytest.mark.parametrize("filename", FORMATS)
def test_metadata_and_checksum_survive_saving(tmp_path, data, filename):
    with Folio.open(tmp_path / filename) as folio:
        folio.post({"uri": str(data), "metadata": {"source": "demo", "year": 2025}}, name="p")
        folio.pin("p")
        folio.save()
        saved = folio.get_model("p")

    with Folio.open(tmp_path / filename) as folio:
        assert folio.get_model("p") == saved
        folio.verify("p")


def test_verify_detects_changed_data_but_extract_does_not(data):
    folio = Folio()
    folio.post(data, name="prices")
    folio.post(1, name="inline")
    folio.pin("prices")
    data.write_text("[3]")

    assert folio.extract("prices") == [3]
    with pytest.raises(ChecksumMismatchError, match="prices") as caught:
        folio.verify()
    assert caught.value.names == ("prices",)


def test_write_refreshes_an_existing_checksum(data):
    folio = Folio()
    folio.post(data, name="pinned")
    folio.post(data, name="loose")
    before = folio.pin("pinned").to_model().checksum

    folio.write([9], "pinned", overwrite=True)
    folio.write([9], "loose", overwrite=True)

    assert folio.get_model("pinned").checksum != before
    assert folio.get_model("loose").checksum is None
    folio.verify("pinned")


def test_hub_edit_refreshes_an_existing_checksum(tmp_path):
    path = tmp_path / "c.yaml"
    Folio.from_dict({"a": 1}).save(path)
    with Hub() as hub:
        hub.post(path, name="main")
        hub.pin("main")

        with hub.edit("main") as folio:
            folio.put(2, name="a")

        hub.verify("main")
        assert hub.extract("main") is folio


@pytest.mark.parametrize("uri", ["https://example.com/a.csv", "python://json.dumps", "catalog.db"])
def test_pin_rejects_unsupported_links(uri):
    folio = Folio()
    folio.post(IoModel(uri=uri), name="x")

    with pytest.raises(ValueError, match="checksums"):
        folio.pin("x")


def test_pin_rejects_sqlite_under_another_extension(tmp_path):
    Folio().save(tmp_path / "catalog.store")
    folio = Folio()
    folio.post(tmp_path / "catalog.store", name="x")

    with pytest.raises(ValueError, match="SQLite"):
        folio.pin("x")


def test_checksums_work_on_other_filesystems():
    io.write({"a": 1}, "memory://folio-test/a.json", overwrite=True)
    folio = Folio()
    folio.post("memory://folio-test/a.json", name="x")

    folio.pin("x")
    folio.verify("x")
    io.delete("memory://folio-test/a.json")


def test_checksum_misuse_is_reported(data):
    folio = Folio.from_dict({"inline": 1, "loose": str(data)})

    with pytest.raises(TypeError, match="inline"):
        folio.pin("inline")
    with pytest.raises(ValueError, match="no checksum"):
        folio.verify("loose")
    with pytest.raises(ValidationError, match="sha256"):
        IoModel(uri="a.csv", checksum="abc")
