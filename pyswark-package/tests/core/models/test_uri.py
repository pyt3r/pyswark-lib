from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest
from pydantic import BaseModel
from pyswark.core.models.uri import Uri


def test_parse_exposes_each_part_of_a_url():
    uri = Uri.parse("scheme://user:secret@Domain.com:8080/my path/a.csv?query=value#section")

    assert uri.scheme == "scheme"
    assert uri.username == "user"
    assert uri.host == "domain.com"
    assert uri.port == 8080
    assert uri.path == "/my path/a.csv"
    assert uri.query == "query=value"
    assert uri.fragment == "section"
    assert uri.extension == "csv"


def test_absent_parts_are_empty():
    uri = Uri.parse("https://example.com")

    assert (uri.username, uri.port, uri.query, uri.fragment) == (None, None, None, None)
    assert (uri.path, uri.extension) == ("", "")


@pytest.mark.parametrize(
    ("text", "scheme", "host", "port"),
    [
        ("s3://bucket/a.csv", "s3", "bucket", None),
        ("s3://my.bucket/a.csv", "s3", "my.bucket", None),
        ("memory://a/b.json", "memory", "a", None),
        ("http://api:8000/x", "http", "api", 8000),
        ("https://my_host.com/x", "https", "my_host.com", None),
        ("http://[::1]:8000/x", "http", "::1", 8000),
    ],
)
def test_explicit_scheme_is_honored(text, scheme, host, port):
    uri = Uri.parse(text)

    assert (uri.scheme, uri.host, uri.port) == (scheme, host, port)
    assert uri.location == text


def test_leading_at_names_a_credential_user():
    uri = Uri.parse("gdrive2://@Alice/some/file.csv")

    assert (uri.username, uri.host, uri.path) == ("Alice", None, "/some/file.csv")


@pytest.mark.parametrize(
    "text",
    [
        "pyswark:///data/data.csv",
        "pyswark://data/data.csv",
        "pyswark:/data/data.csv",
        "pyswark:data/data.csv",
    ],
)
def test_pyswark_path_is_absolute(text):
    uri = Uri.parse(text)

    assert uri.path == "/data/data.csv"
    assert uri.location == "pyswark:///data/data.csv"


@pytest.mark.parametrize("slashes", ["", "/", "//", "///", "////"])
def test_python_path_has_no_slashes_or_extension(slashes):
    uri = Uri.parse(f"python:{slashes}path.to.my.db")

    assert uri.path == "path.to.my.db"
    assert uri.location == "python://path.to.my.db"
    assert uri.extension == ""


@pytest.mark.parametrize(
    ("text", "path"),
    [
        ("file:/path/to/file", "/path/to/file"),
        ("file://path/to/file", "/path/to/file"),
        ("file:///path/to/file", "/path/to/file"),
        ("file:////path//to/file", "/path/to/file"),
        ("file:path/to/file", "path/to/file"),
        ("file:./path/to/file", "path/to/file"),
        ("file-absolute:path/to/file", "/path/to/file"),
        ("file-relative:///path/to/file", "path/to/file"),
    ],
)
def test_file_scheme_resolves_to_a_plain_path(text, path):
    uri = Uri.parse(text)

    assert (uri.scheme, uri.path, uri.location) == ("file", path, path)


@pytest.mark.parametrize(
    "text",
    [
        "path/to/file",
        "v1.2/a.csv",
        "my.dir/a.csv",
        "notes.unknown",
        "localhost/a.csv",
        "/my path/to/a page",
        "/tmp/a#1?.csv",
        "name:data.csv",
        "uri: example.com",
    ],
)
def test_input_without_a_scheme_is_a_file(text):
    uri = Uri.parse(text)

    assert (uri.scheme, uri.host, uri.path) == ("file", None, text)


@pytest.mark.parametrize(
    ("text", "host"),
    [
        ("example.com", "example.com"),
        ("example.com/docs", "example.com"),
        ("example.io:8080/docs", "example.io"),
        ("www.example.xyz/docs", "www.example.xyz"),
    ],
)
def test_web_address_without_a_scheme_is_https(text, host):
    uri = Uri.parse(text)

    assert (uri.scheme, uri.host) == ("https", host)
    assert uri.location == f"https://{text}"


def test_pathlike_input_is_always_a_file():
    assert Uri.parse(Path("example.com")).scheme == "file"


@pytest.mark.parametrize(
    ("text", "extension"),
    [
        ("file.csv.gz", "csv.gz"),
        ("/some.dir/README", ""),
        ("/tmp/.hidden", ""),
        ("/tmp/.hidden.json", "json"),
        ("https://example.com/data.json?x=1.5", "json"),
    ],
)
def test_extension_comes_from_the_file_name(text, extension):
    assert Uri.parse(text).extension == extension


@pytest.mark.parametrize("value", ["", "  ", None, 123, {}, "python:", "http://api:port/x"])
def test_parse_rejects_invalid_input(value):
    with pytest.raises(ValueError):
        Uri.parse(value)


def test_uri_is_immutable_and_keeps_its_text():
    uri = Uri.parse("file:./data.csv")

    assert str(uri) == "file:./data.csv"
    assert Uri.parse(uri) is uri
    with pytest.raises(FrozenInstanceError):
        uri.path = "other"


def test_uri_round_trips_through_a_pydantic_field():
    class Holder(BaseModel):
        uri: Uri

    holder = Holder(uri="file:./data.csv")

    assert holder.model_dump(mode="json") == {"uri": "file:./data.csv"}
    assert Holder.model_validate_json(holder.model_dump_json()) == holder
