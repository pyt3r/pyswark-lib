import os
import subprocess
import sys

import pytest
from pyswark.lib import fsspec

PYTHON_DATA = [1, 2, 3]


def test_round_trip_through_filesystem_and_uri():
    path = f"{__name__}.PYTHON_DATA"
    fs = fsspec.filesystem("python")
    with fs.open(path) as opened:
        assert opened.locate() == PYTHON_DATA
    with fsspec.open(f"python://{path}") as opened:
        assert opened.locate() == PYTHON_DATA
    assert fs.info(path) == {"name": path, "type": "file", "size": None}


def test_falsy_object_loads(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(tmp_path))
    (tmp_path / "falsyfs.py").write_text("EMPTY = []\n")
    sys.modules.pop("falsyfs", None)
    fs = fsspec.filesystem("python")
    try:
        with fs.open("falsyfs.EMPTY") as opened:
            assert opened.locate() == []
        assert fs.exists("falsyfs.EMPTY") is True
    finally:
        sys.modules.pop("falsyfs", None)


def test_missing_path_is_absent_and_locate_raises():
    fs = fsspec.filesystem("python")
    path = "no.such.python.Name"
    assert fs.exists(path) is False
    with pytest.raises(FileNotFoundError):
        fs.info(path)
    with fs.open(path) as opened:
        with pytest.raises(FileNotFoundError):
            opened.locate()


def test_python_scheme_without_slashes():
    path = f"{__name__}.PYTHON_DATA"
    fs = fsspec.filesystem("python")
    with fs.open(f"python:{path}") as opened:
        assert opened.locate() == PYTHON_DATA
    with fsspec.open(f"python:{path}") as opened:
        assert opened.locate() == PYTHON_DATA


def test_write_mode_raises():
    fs = fsspec.filesystem("python")
    with pytest.raises(ValueError, match="read-only"):
        fs.open(f"{__name__}.PYTHON_DATA", mode="w")


def test_reload_through_python_file(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(tmp_path))
    package = tmp_path / "reloadpkg"
    package.mkdir()
    (package / "__init__.py").write_text("")
    module = package / "sub.py"
    module.write_text("class C:\n    attr = 1\n")
    for key in list(sys.modules):
        if key == "reloadpkg" or key.startswith("reloadpkg."):
            del sys.modules[key]
    fs = fsspec.filesystem("python")
    try:
        with fs.open("reloadpkg.sub.C.attr") as opened:
            assert opened.locate() == 1
            module.write_text("class C:\n    attr = 2\n")
            stat = module.stat()
            os.utime(module, (stat.st_atime, stat.st_mtime + 2))
            assert opened.locate() == 1
            assert opened.locate(reload=True) == 2
    finally:
        for key in list(sys.modules):
            if key == "reloadpkg" or key.startswith("reloadpkg."):
                del sys.modules[key]


def test_entry_point_without_importing_pyswark():
    script = (
        "import fsspec; "
        "cls = fsspec.get_filesystem_class('python'); "
        "assert cls.__name__ == 'PythonFileSystem'"
    )
    result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
