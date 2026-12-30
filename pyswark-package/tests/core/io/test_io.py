from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pandas
import pytest
from pyswark.core.io import api, datahandler, http_fetch
from pyswark.core.io.base import CannotOverwrite
from pyswark.lib.pydantic import base

PYTHON_DATA = [1, 2, 3]


class MockPjson(base.BaseModel):
    i: int
    f: float


@dataclass(frozen=True)
class RoundTrip:
    filename: str
    payload: Any
    equal: Callable[[Any, Any], None]


def _equal(left, right):
    assert left == right


def _frame_equal(left, right):
    pandas.testing.assert_frame_equal(left, right)


def _pjson_equal(left, right):
    assert left.toDict() == right.toDict()


ROUND_TRIPS = [
    RoundTrip("df.csv", pandas.DataFrame({"a": [1, 2, 3]}), _frame_equal),
    RoundTrip("df.csv.gz", pandas.DataFrame({"a": [1, 2, 3]}), _frame_equal),
    RoundTrip("df.parquet", pandas.DataFrame({"a": [1, 2, 3]}), _frame_equal),
    RoundTrip("data.json", {"a": 1, "b": 2}, _equal),
    RoundTrip("data.yaml", {"a": 1, "b": 2}, _equal),
    RoundTrip("docs.docs.yaml", [{"a": 1, "b": 2}, {"c": 3}], _equal),
    RoundTrip("y.pjson", MockPjson(i=1, f=2.0), _pjson_equal),
    RoundTrip("file.html", "<html> Hello World </html>", _equal),
]


@pytest.mark.parametrize(
    "uri, expected",
    [
        ("file://data.csv", True),
        ("http://data.csv", True),
        ("https://data.csv", True),
        ("data.csv", True),
        (123, False),
        (None, False),
        ({}, False),
        ("notes.unknown", False),
    ],
    ids=[
        "file",
        "http",
        "https",
        "bare-csv",
        "int",
        "none",
        "dict",
        "unknown-ext",
    ],
)
def test_is_uri_accepts_known_schemes_and_extensions(uri, expected):
    assert api.isUri(uri) is expected


@pytest.mark.parametrize("case", ROUND_TRIPS, ids=[case.filename for case in ROUND_TRIPS])
def test_format_round_trips_through_write_and_read(tmp_path, case):
    uri = tmp_path / case.filename

    api.write(case.payload, uri)
    loaded = api.read(uri)

    case.equal(case.payload, loaded)


def test_csv_handler_tracks_exists_and_rm(tmp_path):
    raw = pandas.DataFrame({"a": [1, 2, 3]})
    uri = tmp_path / "df.csv"
    handler = api.acquire(uri)

    assert not handler.exists()

    api.write(raw, uri)

    assert handler.exists()
    pandas.testing.assert_frame_equal(raw, api.read(uri))

    handler.rm()

    assert not handler.exists()


def test_csv_gz_handler_tracks_exists_and_rm(tmp_path):
    raw = pandas.DataFrame({"a": [1, 2, 3]})
    uri = tmp_path / "df.csv.gz"
    handler = api.acquire(uri)

    assert not handler.exists()

    api.write(raw, uri)

    assert handler.exists()
    pandas.testing.assert_frame_equal(raw, api.read(uri))

    handler.rm()

    assert not handler.exists()


def test_write_refuses_to_clobber_without_overwrite(tmp_path):
    uri = tmp_path / "data.json"
    api.write({"a": 1}, uri)

    with pytest.raises(CannotOverwrite, match="data.json"):
        api.write({"a": 2}, uri)

    assert api.read(uri) == {"a": 1}


def test_write_overwrite_replaces_existing_json(tmp_path):
    uri = tmp_path / "data.json"
    api.write({"a": 1}, uri)

    api.write({"a": 2}, uri, overwrite=True)

    assert api.read(uri) == {"a": 2}


def test_html_url_read_uses_fetch_then_round_trips(tmp_path, monkeypatch):
    html = "<html> Hello Google </html>"
    monkeypatch.setattr(http_fetch, "fetch", lambda url, **kw: html)

    raw = api.read("google.com")
    uri = tmp_path / "google.html"
    api.write(raw, uri)

    assert api.read(uri) == html


def test_python_handler_reads_module_attribute():
    uri = f"python://{__name__}.PYTHON_DATA"
    handler = datahandler.get("python")(uri)

    assert handler.exists()
    assert handler.read() == PYTHON_DATA


@pytest.fixture
def python_data_uri():
    uri = f"python://{__name__}.PYTHON_DATA"
    yield uri
    api.read(uri, reloadmodule=True)


def test_python_read_reloadmodule_restores_mutated_attribute(python_data_uri):
    data = api.read(python_data_uri)
    assert data == [1, 2, 3]

    data.append(4)
    assert api.read(python_data_uri, reloadmodule=False) == [1, 2, 3, 4]
    assert api.read(python_data_uri, reloadmodule=True) == [1, 2, 3]


@pytest.mark.parametrize(
    "text, expected",
    [
        ("- a\n- b\n- c: 3\n", ["a", "b", {"c": 3}]),
        ('[ \n  "a",\n  "b",\n  {\n    "c": 3\n  }\n ]', ["a", "b", {"c": 3}]),
        ("---\na\n---\nb\n---\nc: 3\n", ["a", "b", {"c": 3}]),
    ],
    ids=["yaml-list", "json-list", "yaml-multidoc"],
)
def test_string_handler_parses_yaml_and_json(text, expected):
    result = api.read(text, datahandler=datahandler.DataHandler.STRING)

    assert result == expected


def test_yaml_docs_write_rejects_a_mapping(tmp_path):
    with pytest.raises(TypeError, match="Cannot write yaml documents"):
        api.write({"a": 1}, tmp_path / "docs.docs.yaml")


def test_string_handler_rejects_unparseable_text():
    with pytest.raises(ValueError, match="Unable to parse"):
        api.read("{{{", datahandler="string")
