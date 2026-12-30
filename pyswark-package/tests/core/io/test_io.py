import gzip
import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pandas
import pytest
from pyswark.core import fsspec, io
from pyswark.core.io import CannotOverwrite, api, registry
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
        ("", False),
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
        "empty",
    ],
)
def test_can_read_accepts_known_schemes_and_extensions(uri, expected):
    assert io.can_read(uri) is expected


@pytest.mark.parametrize("case", ROUND_TRIPS, ids=[case.filename for case in ROUND_TRIPS])
def test_format_round_trips_through_write_and_read(tmp_path, case):
    uri = tmp_path / case.filename

    io.write(case.payload, uri)
    loaded = io.read(uri)

    case.equal(case.payload, loaded)


def test_csv_handler_tracks_exists_and_delete(tmp_path):
    raw = pandas.DataFrame({"a": [1, 2, 3]})
    uri = tmp_path / "df.csv"
    assert not io.exists(uri)

    io.write(raw, uri)

    assert io.exists(uri)
    pandas.testing.assert_frame_equal(raw, io.read(uri))

    io.delete(uri)

    assert not io.exists(uri)


def test_csv_gz_handler_tracks_exists_and_delete(tmp_path):
    raw = pandas.DataFrame({"a": [1, 2, 3]})
    uri = tmp_path / "df.csv.gz"
    assert not io.exists(uri)

    io.write(raw, uri)

    assert io.exists(uri)
    pandas.testing.assert_frame_equal(raw, io.read(uri))

    io.delete(uri)

    assert not io.exists(uri)


def test_write_refuses_to_clobber_without_overwrite(tmp_path):
    uri = tmp_path / "data.json"
    io.write({"a": 1}, uri)

    with pytest.raises(CannotOverwrite, match="data.json"):
        io.write({"a": 2}, uri)

    assert io.read(uri) == {"a": 1}


def test_write_overwrite_replaces_existing_json(tmp_path):
    uri = tmp_path / "data.json"
    io.write({"a": 1}, uri)

    io.write({"a": 2}, uri, overwrite=True)

    assert io.read(uri) == {"a": 2}


def test_html_url_read_uses_fetch_then_round_trips(tmp_path, monkeypatch):
    html = "<html> Hello Google </html>"
    raw = io.read("google.com", transport={"fetcher": lambda url: html})
    uri = tmp_path / "google.html"
    io.write(raw, uri)

    assert io.read(uri) == html


def test_python_handler_reads_module_attribute():
    uri = f"python://{__name__}.PYTHON_DATA"
    assert io.exists(uri)
    assert io.read(uri) == PYTHON_DATA


@pytest.fixture
def python_data_uri():
    uri = f"python://{__name__}.PYTHON_DATA"
    yield uri
    io.read(uri, transport={"reloadmodule": True})


def test_python_read_reloadmodule_restores_mutated_attribute(python_data_uri):
    data = io.read(python_data_uri)
    assert data == [1, 2, 3]

    data.append(4)
    assert io.read(python_data_uri, transport={"reloadmodule": False}) == [1, 2, 3, 4]
    assert io.read(python_data_uri, transport={"reloadmodule": True}) == [1, 2, 3]


@pytest.mark.parametrize(
    "text, expected",
    [
        ("- a\n- b\n- c: 3\n", ["a", "b", {"c": 3}]),
        ('[ \n  "a",\n  "b",\n  {\n    "c": 3\n  }\n ]', ["a", "b", {"c": 3}]),
        ("---\na\n---\nb\n---\nc: 3\n", ["a", "b", {"c": 3}]),
    ],
    ids=["yaml-list", "json-list", "yaml-multidoc"],
)
def test_parse_parses_yaml_and_json(text, expected):
    result = io.parse(text)

    assert result == expected


def test_yaml_docs_write_rejects_a_mapping(tmp_path):
    with pytest.raises(TypeError, match="Cannot write yaml documents"):
        io.write({"a": 1}, tmp_path / "docs.docs.yaml")


def test_parse_rejects_unparseable_text():
    with pytest.raises(ValueError, match="Unable to parse"):
        io.parse("{{{")


def test_python_read_does_not_reload_by_default(python_data_uri):
    data = io.read(python_data_uri)
    data.append(4)

    assert io.read(python_data_uri) is data


def test_python_read_honors_reload(python_data_uri):
    io.read(python_data_uri).append(4)

    assert io.read(python_data_uri, transport={"reload": False}) == [1, 2, 3, 4]
    assert io.read(python_data_uri, transport={"reload": True}) == [1, 2, 3]


@pytest.mark.parametrize("filename", ["df.csv", "df.csv.gz"])
def test_csv_read_keeps_defaults_alongside_caller_options(tmp_path, filename):
    raw = pandas.DataFrame({"a": [1, 2, 3]})
    uri = tmp_path / filename
    io.write(raw, uri)

    pandas.testing.assert_frame_equal(io.read(uri, nrows=2), raw.head(2))


def test_csv_read_lets_caller_options_override_defaults(tmp_path):
    uri = tmp_path / "df.csv"
    uri.write_text("a,b\n1,2\n")

    assert io.read(uri, index_col=None).columns.tolist() == ["a", "b"]


def test_csv_gz_write_always_compresses(tmp_path):
    uri = tmp_path / "df.csv.gz"

    io.write(pandas.DataFrame({"a": [1]}), uri, index=False, compression=None)

    assert gzip.decompress(uri.read_bytes()) == b"a\n1\n"


def test_parquet_read_passes_caller_options(tmp_path):
    uri = tmp_path / "df.parquet"
    io.write(pandas.DataFrame({"a": [1], "b": [2]}), uri)

    assert io.read(uri, columns=["b"]).columns.tolist() == ["b"]


def test_exists_resolves_package_paths():
    assert io.exists("pyswark:/data/df.csv")


def test_delete_resolves_package_paths(tmp_path, monkeypatch):
    target = tmp_path / "note.txt"
    target.write_text("hello")
    monkeypatch.setattr(fsspec, "_PACKAGE_ROOT", tmp_path)

    io.delete("pyswark:/note.txt")

    assert not target.exists()


def test_failed_overwrite_keeps_the_old_file(tmp_path):
    uri = tmp_path / "data.json"
    io.write({"a": 1}, uri)

    with pytest.raises(TypeError):
        io.write({"a": 2, "b": object()}, uri, overwrite=True)

    assert io.read(uri) == {"a": 1}
    assert list(tmp_path.iterdir()) == [uri]


def test_overwrite_replaces_gzip_and_keeps_permissions(tmp_path):
    uri = tmp_path / "df.csv.gz"
    io.write(pandas.DataFrame({"a": [1]}), uri)
    uri.chmod(0o640)
    replacement = pandas.DataFrame({"a": [2]})

    io.write(replacement, uri, overwrite=True)

    pandas.testing.assert_frame_equal(io.read(uri), replacement)
    assert uri.stat().st_mode & 0o777 == 0o640


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("a.v2.csv", "csv"),
        ("a.v2.csv.gz", "csv.gz"),
        ("a.v2.docs.yaml", "yaml_docs"),
    ],
)
def test_find_format_matches_the_longest_known_extension(filename, expected):
    assert io.find_format(f"/tmp/{filename}").name == expected


def test_other_schemes_round_trip_through_fsspec():
    uri = "memory://pyswark-tests/data.json"

    io.write({"a": 1}, uri)
    try:
        assert io.read(uri) == {"a": 1}
    finally:
        io.delete(uri)


@pytest.mark.parametrize("filename", ["a#1.json", "a?1.json"])
def test_local_file_names_keep_url_characters(tmp_path, filename):
    io.write({"a": 1}, tmp_path / filename)

    assert [p.name for p in tmp_path.iterdir()] == [filename]
    assert io.read(tmp_path / filename) == {"a": 1}


def test_parse_keeps_url_characters():
    assert io.parse('a: "x#y//z"') == {"a": "x#y//z"}


@pytest.mark.parametrize(
    ("name", "expected"),
    [("csv", "csv"), ("text", "text"), ("yml", "yaml"), ("df.csv", "csv"), ("TEXT", "text")],
)
def test_formats_accept_names_extensions_and_aliases(name, expected):
    assert io.get_format(name).name == expected


def test_unknown_format_raises(tmp_path):
    with pytest.raises(ValueError, match="unknown format 'nope'"):
        io.read(tmp_path / "a.json", format="nope")


def test_unknown_option_raises(tmp_path):
    with pytest.raises(TypeError):
        io.write("hello", tmp_path / "a.txt", colour="red")


def test_registered_format_round_trips(tmp_path, monkeypatch):
    monkeypatch.setattr(registry, "_by_name", dict(registry._by_name))
    monkeypatch.setattr(registry, "_by_extension", dict(registry._by_extension))
    io.register_format(
        "lines",
        read=lambda fp: fp.read().splitlines(),
        write=lambda data, fp: fp.write("\n".join(data)),
        extensions=["lines"],
    )

    io.write(["a", "b"], tmp_path / "x.lines")

    assert io.read(tmp_path / "x.lines") == ["a", "b"]


def test_open_returns_a_raw_file(tmp_path):
    with io.open(tmp_path / "raw.bin", "wb") as fp:
        fp.write(b"abc")

    with io.open(tmp_path / "raw.bin") as fp:
        assert fp.read() == b"abc"


def test_http_writes_are_refused():
    with pytest.raises(ValueError, match="read-only"):
        io.write({}, "https://example.com/a.json")


def test_io_logs_at_debug(tmp_path, caplog):
    with caplog.at_level(logging.DEBUG, logger="pyswark.core.io"):
        io.write("hello", tmp_path / "a.txt")

    assert [(r.name, r.levelno) for r in caplog.records] == [("pyswark.core.io", logging.DEBUG)]


def test_legacy_api_still_works_with_a_warning(tmp_path, python_data_uri):
    with pytest.warns(DeprecationWarning):
        api.write({"a": 1}, tmp_path / "data", datahandler="json")
    with pytest.warns(DeprecationWarning):
        assert api.read(tmp_path / "data", "json") == {"a": 1}
    with pytest.warns(DeprecationWarning):
        assert api.read(python_data_uri, reload=True) == [1, 2, 3]
    with pytest.warns(DeprecationWarning):
        assert api.isUri("a.csv")
