from pathlib import Path

import pyswark
import pytest
from fsspec.implementations.local import LocalFileSystem
from pyswark.core import fsspec


@pytest.fixture
def store(tmp_path, monkeypatch):
    """A credentialed local filesystem and the list of credential lookups."""
    calls = []
    root = tmp_path / "root"
    root.mkdir()

    def provider(username, scheme):
        calls.append((username, scheme))
        return {"auto_mkdir": True, "path": str(root)}

    class Store(LocalFileSystem):
        protocol = "store"

        def __init__(self, path=None, **kwargs):
            super().__init__(skip_instance_cache=True, **kwargs)

    fsspec._fsspec.register_implementation("store", Store, clobber=True)
    fsspec.set_credential_provider(provider)
    yield root, calls
    fsspec.set_credential_provider(None)


def test_open_resolves_paths_under_the_credential_root(store):
    root, calls = store

    with fsspec.open("store://@Alice/sub/file.txt", "w") as fp:
        fp.write("hi")

    assert (root / "sub/file.txt").read_text() == "hi"
    assert calls == [("alice", "store")]


def test_resolve_fetches_credentials_once(store):
    root, calls = store

    _, path = fsspec.resolve("store://@alice/file.txt")

    assert Path(path) == root / "file.txt"
    assert len(calls) == 1


def test_filesystem_uses_the_named_credentials(store):
    _, calls = store

    fsspec.filesystem("store", username="bob")

    assert calls == [("bob", "store")]


def test_plain_filesystem_needs_no_credentials(store):
    _, calls = store

    assert isinstance(fsspec.filesystem("file"), LocalFileSystem)
    assert calls == []


def test_pyswark_uri_resolves_inside_the_package():
    _, path = fsspec.resolve("pyswark:/data/df.csv")

    assert Path(path) == Path(pyswark.__file__).parent / "data/df.csv"


def test_gdrive_open_accepts_root_relative_paths(monkeypatch):
    import pydrive2.fs

    monkeypatch.setattr(pydrive2.fs.GDriveFileSystem, "open", lambda self, path, **kw: path)
    fs = object.__new__(fsspec.GDriveFileSystem)
    fs._pyswark_root = "root/drive"

    assert fs.open("file.csv") == "root/drive/file.csv"
    assert fs.open("root/drive/file.csv") == "root/drive/file.csv"
