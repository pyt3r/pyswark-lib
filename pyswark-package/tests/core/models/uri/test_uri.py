from pathlib import Path

import pytest
from pyswark.core.models.uri.base import UriModel
from pyswark.core.models.uri.ext import Ext


@pytest.mark.parametrize(
    "uri",
    [
        "pyswark:///data/data.csv",
        "pyswark://data/data.csv",
        "pyswark:/data/data.csv",
        "pyswark:data/data.csv",
    ],
)
def test_pyswark_uri_path_is_absolute(uri):
    assert UriModel(uri).path == "/data/data.csv"


@pytest.mark.parametrize(
    "uri",
    [
        "python:path.to.my.Class",
        "python:/path.to.my.Class",
        "python://path.to.my.Class",
        "python:///path.to.my.Class",
        "python:////path.to.my.Class",
    ],
)
def test_python_uri_path_drops_leading_slashes(uri):
    assert UriModel(uri).path == "path.to.my.Class"


@pytest.mark.parametrize(
    "uri",
    [
        "file-absolute:path/to/file",
        "file-absolute:/path/to/file",
        "file-absolute://path/to/file",
        "file-absolute:///path/to/file",
        "file-absolute:////path/to/file",
        "file:/path/to/file",
        "file://path/to/file",
        "file:///path/to/file",
        "file:////path/to/file",
    ],
)
def test_absolute_file_uri_path_keeps_the_leading_slash(uri):
    assert UriModel(uri).path == "/path/to/file"


@pytest.mark.parametrize(
    "uri",
    [
        "file-relative:path/to/file",
        "file-relative:/path/to/file",
        "file-relative://path/to/file",
        "file-relative:///path/to/file",
        "file-relative:////path/to/file",
        "file:path/to/file",
    ],
)
def test_relative_file_uri_path_drops_the_leading_slash(uri):
    assert UriModel(uri).path == "path/to/file"


@pytest.mark.parametrize(
    "uri",
    [
        "scheme://username:password@domain.com:8080/my path/to/a page?query=value#section",
        "username:password@domain.com:8080/my path/to/a page",
        "username@domain.com:8080/my path/to/a page",
        "domain.com:8080/my path/to/a page",
        "domain.com/my path/to/a page",
        "/my path/to/a page",
    ],
)
def test_url_path_is_recovered_from_partial_forms(uri):
    assert UriModel(uri).path == "/my path/to/a page"


def test_full_url_exposes_each_part():
    model = UriModel(
        "scheme://username:password@domain.com:8080/my path/to/a page?query=value#section"
    )

    assert model.username == "username"
    assert model.password == "password"
    assert model.host == "domain.com"
    assert model.port == "8080"
    assert model.path == "/my path/to/a page"
    assert model.query == "query=value"
    assert model.fragment == "section"


@pytest.mark.parametrize(
    ("uri", "username", "host", "path"),
    [
        ("phb2114@gdrive2/PUBLIC/data.json", "phb2114", "gdrive2", "/PUBLIC/data.json"),
        ("burrows.peter.h@gdrive2/tmp/file.csv", "burrows.peter.h", "gdrive2", "/tmp/file.csv"),
        ("pyt3rb@s-gdrive2/keepme.json", "pyt3rb", "s-gdrive2", "/keepme.json"),
    ],
)
def test_username_at_protocol_uri_splits_user_host_and_path(uri, username, host, path):
    model = UriModel(uri)

    assert model.username == username
    assert model.host == host
    assert model.path == path
    assert model.scheme is None


def test_username_at_protocol_uri_without_path():
    model = UriModel("phb2114@gdrive2")

    assert model.username == "phb2114"
    assert model.host == "gdrive2"
    assert model.path is None


def test_standard_user_at_host_uri_is_unchanged():
    model = UriModel("user@domain.com/path")

    assert model.username == "user"
    assert model.host == "domain.com"
    assert model.path == "/path"


def test_bare_relative_path_has_no_user_or_host():
    model = UriModel("path/to/file")

    assert model.username is None
    assert model.host is None


@pytest.mark.parametrize(
    ("uri", "scheme"),
    [
        ("www.example.com/docs", "https"),
        ("https://example.com/docs", "https"),
        ("http://example.com/docs", "http"),
        ("example.com/docs", "https"),
    ],
)
def test_http_guess_picks_the_scheme(uri, scheme):
    assert UriModel(uri).scheme == scheme


@pytest.mark.parametrize(
    ("uri", "expected"),
    [
        ("file:path/to/file", "path/to/file"),
        ("file:/path/to/file", "/path/to/file"),
        ("python:path.to.my.Class", "python://path.to.my.Class"),
        ("pyswark:///data/data.csv", "pyswark:///data/data.csv"),
    ],
)
def test_fsspec_form_matches_the_scheme(uri, expected):
    assert UriModel(uri).fsspec == expected


@pytest.mark.parametrize(
    ("value", "attr", "expected"),
    [
        ("file.csv.gz", "full", "csv.gz"),
        ("file.csv.gz", "root", "csv"),
        ("file.csv.gz", "absolute", "gz"),
        ("dir.gluedbc", "name", "dir"),
        ("/path/to/dir.gluedbc/", "name", "dir"),
        ("file.csv.gz", "name", "file"),
        ("README", "name", "README"),
        ("README", "full", ""),
        ("README", "root", ""),
        ("README", "absolute", ""),
        ("", "name", ""),
        (Path("dir.gluedbc"), "name", "dir"),
        (Path("/path/to/dir.gluedbc/"), "name", "dir"),
        (Path("file.csv.gz"), "full", "csv.gz"),
    ],
)
def test_ext_reads_name_and_suffix_parts(value, attr, expected):
    assert getattr(Ext(value), attr) == expected
