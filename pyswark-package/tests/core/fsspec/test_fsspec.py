from pathlib import Path

import pyswark
from pyswark.core.fsspec import fsspec

from core.fsspec.helpers import MOCK_SEKRET


def test_filesystem_with_target_username_forwards_protocol_and_username(monkeypatch):
    captured = {}

    def fake_filesystem(protocol, **kwargs):
        captured["protocol"] = protocol
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(fsspec._fsspec, "filesystem", fake_filesystem)
    monkeypatch.setattr("pyswark.core.fsspec.fix.sekrets_api.get", lambda *a, **k: MOCK_SEKRET)

    fsspec.filesystem("gdrive2", target_username="alice")

    assert captured["protocol"] == "gdrive2"
    assert captured["target_username"] == "alice"
    assert captured["client_id"] == "abc"


def test_filesystem_plain_forwards_protocol():
    fs = fsspec.filesystem("file")

    protocol = fs.protocol
    if isinstance(protocol, (tuple, list)):
        assert "file" in protocol
    else:
        assert protocol == "file"


def test_pyswark_filesystem_opens_package_relative_path():
    fs = fsspec.filesystem("pyswark")
    expected = Path(pyswark.__file__).parent / "data/df.csv"

    with fs.open("data/df.csv", "rb") as fp:
        body = fp.read()

    assert body == expected.read_bytes()
