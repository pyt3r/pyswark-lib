import pickle

import pytest
from pyswark.core import io
from pyswark.core.models.body import Body
from pyswark.folio import (
    CatalogError,
    DecodeError,
    ExtractError,
    Folio,
    Hub,
    InvalidRecordError,
    IoModel,
    MissingDependencyError,
    RecordNotFoundError,
    ResourceNotFoundError,
    UnsupportedFormatError,
)


def _raise(error):
    def read(*args, **kwargs):
        raise error

    return read


def _catalog(link):
    folio = Folio()
    folio.post(link, name="prices")
    return folio


@pytest.fixture
def files(tmp_path):
    for name, text in {
        "bad.json": "{",
        "bad.yaml": "a: [",
        "bad.csv.gz": "plain",
        "bad.parquet": "plain",
        "bad.db": "plain",
        "good.json": "{}",
    }.items():
        (tmp_path / name).write_text(text)
    return tmp_path


@pytest.mark.parametrize(
    ("filename", "settings", "expected", "builtin"),
    [
        ("missing.csv", {}, ResourceNotFoundError, FileNotFoundError),
        ("missing.db", {}, ResourceNotFoundError, FileNotFoundError),
        ("good.json", {"format": "nope"}, UnsupportedFormatError, ValueError),
        ("data.unknown", {}, UnsupportedFormatError, ValueError),
        (
            "good.json",
            {"uri": "python://json.dumps", "format": "csv"},
            UnsupportedFormatError,
            ValueError,
        ),
        (
            "good.json",
            {"uri": "python://no_such_module_here.x"},
            ResourceNotFoundError,
            FileNotFoundError,
        ),
        ("good.json", {"uri": ""}, InvalidRecordError, ValueError),
        ("good.json", {"uri": "nosuchprotocol://host/a.csv"}, InvalidRecordError, ValueError),
        ("good.json", {"uri": "memory:///a.db"}, InvalidRecordError, ValueError),
        (
            "good.json",
            {"uri": "https://example.com/a", "transport": {"fetcher": "nope"}},
            InvalidRecordError,
            ValueError,
        ),
        ("bad.json", {}, DecodeError, ValueError),
        ("bad.yaml", {}, DecodeError, ValueError),
        ("bad.csv.gz", {}, DecodeError, ValueError),
        ("bad.parquet", {}, DecodeError, ValueError),
        ("bad.db", {}, DecodeError, ValueError),
    ],
)
def test_extract_failures_name_the_record_and_uri(files, filename, settings, expected, builtin):
    link = IoModel(**{"uri": str(files / filename), **settings})

    with pytest.raises(expected) as caught:
        _catalog(link).extract("prices")

    error = caught.value
    assert isinstance(error, ExtractError)
    assert isinstance(error, builtin)
    assert isinstance(error, CatalogError)
    assert (error.name, error.uri) == ("prices", link.uri)
    assert "'prices'" in str(error) and link.uri in str(error)
    assert error.__cause__ is not None


def test_missing_dependency_is_an_import_error(files):
    io.register_format("needsdep", read=_raise(ImportError("install something")))
    link = IoModel(uri=files / "good.json", format="needsdep")

    with pytest.raises(MissingDependencyError, match="install something") as caught:
        _catalog(link).extract("prices")

    assert isinstance(caught.value, ImportError)


def test_other_failures_keep_their_type_and_gain_a_note(files):
    io.register_fetcher("offline", _raise(ConnectionError("offline")))
    link = IoModel(uri="https://example.com/a.csv", transport={"fetcher": "offline"})

    with pytest.raises(ConnectionError) as caught:
        _catalog(link).extract("prices")

    assert caught.value.__notes__ == [
        "while extracting record 'prices' (https://example.com/a.csv)"
    ]


def test_catalog_errors_from_a_read_keep_their_type(files):
    io.register_format("needscred", read=_raise(RecordNotFoundError("no credential")))
    link = IoModel(uri=files / "good.json", format="needscred")

    with pytest.raises(RecordNotFoundError, match="no credential"):
        _catalog(link).extract("prices")


def test_corrupt_stored_record_is_invalid_without_echoing_contents():
    body = Body(model=IoModel.getUri(), contents='{"uri": "a.csv", "options": "hunter2"}')

    with pytest.raises(InvalidRecordError, match="options") as caught:
        _catalog(body).extract("prices")

    assert "hunter2" not in str(caught.value)
    assert caught.value.uri is None


def test_legacy_inline_text_is_not_echoed():
    with pytest.raises(DecodeError) as caught:
        _catalog(IoModel(uri="hunter2: [", format="string")).extract("prices")

    assert "hunter2" not in str(caught.value)


def test_custom_extract_hook_errors_pass_through():
    class Custom(Folio):
        def extract_value(self, model):
            return model.read()

    folio = Custom()
    folio.post("missing-file.csv", name="prices")

    with pytest.raises(FileNotFoundError) as caught:
        folio.extract("prices")

    assert type(caught.value) is FileNotFoundError


def test_hub_reports_a_missing_catalog(tmp_path):
    hub = Hub()
    hub.post(tmp_path / "missing.yaml", name="market")

    with pytest.raises(ResourceNotFoundError, match="market"):
        hub.extract("market")


def test_errors_survive_pickling():
    with pytest.raises(ResourceNotFoundError) as caught:
        _catalog("missing-file.csv").extract("prices")

    restored = pickle.loads(pickle.dumps(caught.value))

    assert str(restored) == str(caught.value)
    assert restored.name == "prices"
