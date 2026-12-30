from pathlib import Path

import pyswark
import pytest
from pyswark.core.fsspec import fix
from pyswark.core.fsspec.fix import Gdrive2, Handler, Pyswark

from core.fsspec.helpers import MOCK_SEKRET


@pytest.mark.parametrize(
    "kwargs, scheme, username",
    [
        ({"uri": "gdrive2://@alice/some/file.csv"}, "gdrive2", "alice"),
        ({"uri": "http://example.com/data.csv"}, "http", ""),
        ({"scheme": "S3", "username": "Bob"}, "s3", "bob"),
        (
            {"uri": "gdrive2://@alice/f.txt", "scheme": "other", "username": "other"},
            "other",
            "other",
        ),
        ({"scheme": "s3"}, "s3", ""),
    ],
    ids=["uri-username", "uri-no-username", "scheme-username", "explicit-wins", "scheme-only"],
)
def test_handler_parses_scheme_and_username(kwargs, scheme, username):
    handler = Handler(**kwargs)

    assert handler.scheme == scheme
    assert handler.username == username


def test_handler_get_path_returns_uri_path():
    handler = Handler(uri="s3://@bob/data/file.csv")

    assert handler.getPath() == Path("/data/file.csv")


def test_get_handler_requires_uri_scheme_or_username():
    with pytest.raises(ValueError, match="at least one"):
        Handler.getHandler()


def test_get_handler_returns_none_for_unknown_scheme():
    assert Handler.getHandler(scheme="s3", username="alice") is None


def test_get_handler_dispatches_to_gdrive2():
    handler = Handler.getHandler(uri="gdrive2://@alice/file.csv")

    assert isinstance(handler, Gdrive2)


def test_pyswark_handler_get_sekret_returns_empty():
    handler = Handler.getHandler(scheme="pyswark")

    assert handler.getSekret() == {}


def test_gdrive2_get_sekret_returns_full_creds(monkeypatch):
    monkeypatch.setattr(Gdrive2, "_getSekret", lambda self: MOCK_SEKRET)
    handler = Gdrive2(uri="gdrive2://@alice/file.csv")

    sekret = handler.getSekret()

    assert "path" in sekret
    assert "client_id" in sekret


def test_gdrive2_get_path_joins_root_and_relative(monkeypatch):
    monkeypatch.setattr(Gdrive2, "_getSekret", lambda self: MOCK_SEKRET)
    handler = Gdrive2(uri="gdrive2://@alice/sub/file.csv")

    assert handler.getPath() == Path("/root/drive/sub/file.csv")


def test_gdrive2_get_path_defaults_root_when_sekret_has_no_path(monkeypatch):
    monkeypatch.setattr(Gdrive2, "_getSekret", lambda self: {"client_id": "abc"})
    handler = Gdrive2(uri="gdrive2://@alice/file.csv")

    assert handler.getPath() == Path("file.csv")


def test_open_decorator_injects_protocol_and_creds(monkeypatch):
    monkeypatch.setattr(Gdrive2, "_getSekret", lambda self: MOCK_SEKRET)
    calls = []

    @fix.open
    def fake_open(uri, *args, **kwargs):
        calls.append((uri, args, kwargs))

    fake_open("gdrive2://@alice/sub/file.csv", "rb")
    uri, args, kwargs = calls[0]

    assert isinstance(uri, Path)
    assert "sub/file.csv" in str(uri)
    assert args == ("rb",)
    assert kwargs["protocol"] == "gdrive2"
    assert kwargs["client_id"] == "abc"


def test_filesystem_decorator_injects_creds_for_target_username(monkeypatch):
    monkeypatch.setattr(fix.sekrets_api, "get", lambda *a, **k: MOCK_SEKRET)
    calls = []

    @fix.filesystem
    def fake_fs(protocol, **kwargs):
        calls.append((protocol, kwargs))

    fake_fs("gdrive2", target_username="alice")
    protocol, kwargs = calls[0]

    assert protocol == "gdrive2"
    assert kwargs["client_id"] == "abc"


def test_filesystem_decorator_skips_injection_without_target_username():
    calls = []

    @fix.filesystem
    def fake_fs(protocol, **kwargs):
        calls.append((protocol, kwargs))

    fake_fs("s3", bucket="my-bucket")
    _, kwargs = calls[0]

    assert kwargs["bucket"] == "my-bucket"
    assert "client_id" not in kwargs


def test_get_handler_dispatches_to_pyswark():
    handler = Handler.getHandler(uri="pyswark://data/df.csv")

    assert isinstance(handler, Pyswark)


def test_pyswark_get_path_returns_absolute_package_path():
    handler = Pyswark(uri="pyswark:///data/df.csv", scheme="pyswark")
    expected = Path(pyswark.__file__).parent / "data/df.csv"

    assert handler.getPath() == expected


def test_pyswark_get_sekret_returns_empty():
    handler = Pyswark(uri="pyswark://data/df.csv")

    assert handler.getSekret() == {}


def test_open_decorator_resolves_pyswark_uri():
    calls = []

    @fix.open
    def fake_open(uri, *args, **kwargs):
        calls.append((uri, kwargs))

    fake_open("pyswark://data/df.csv")
    uri, kwargs = calls[0]
    expected = Path(pyswark.__file__).parent / "data/df.csv"

    assert uri == expected
    assert kwargs["protocol"] == "pyswark"
