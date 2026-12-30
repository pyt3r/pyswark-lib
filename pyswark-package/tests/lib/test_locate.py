import os
from pathlib import Path

import pytest
from pyswark.lib.locate import locate

from lib.helpers import drop_modules


@pytest.fixture
def scratch(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(tmp_path))
    names: list[str] = []

    def write(files: dict[str, str]) -> None:
        for rel, source in files.items():
            path = tmp_path / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(source)
            names.append(rel.split("/", 1)[0].removesuffix(".py"))

    yield write

    drop_modules(*names)


def test_module_attribute_and_nested_attribute(scratch):
    scratch(
        {
            "probe/__init__.py": "MARK = 'pkg'\n",
            "probe/mod.py": "VALUE = 1\nclass Box:\n    attr = 2\n",
        }
    )

    assert locate("probe").MARK == "pkg"
    assert locate("probe.mod.VALUE") == 1
    assert locate("probe.mod.Box.attr") == 2


def test_falsy_values_are_found(scratch):
    scratch({"falsy.py": "EMPTY = []\nZERO = 0\nNOTHING = None\n"})

    assert locate("falsy.EMPTY") == []
    assert locate("falsy.ZERO") == 0
    assert locate("falsy.NOTHING") is None


def test_missing_module_and_attribute_raise_lookup_error(scratch):
    scratch({"present.py": "VALUE = 1\n"})

    with pytest.raises(LookupError):
        locate("absent.module.Name")
    with pytest.raises(LookupError):
        locate("present.MISSING")


def test_empty_path_raises_lookup_error():
    with pytest.raises(LookupError):
        locate("")


@pytest.mark.parametrize("path", ["a-b", "foo..bar", ".foo", "1mod"])
def test_invalid_path_raises_lookup_error(path):
    with pytest.raises(LookupError, match=path):
        locate(path)


def test_module_body_exception_propagates(scratch):
    scratch({"boom.py": "raise RuntimeError('boom')\n"})

    with pytest.raises(RuntimeError, match="boom"):
        locate("boom")


def test_broken_inner_import_propagates(scratch):
    scratch({"outer.py": "import definitely_missing_xyz\nVALUE = 1\n"})

    with pytest.raises(ModuleNotFoundError, match="definitely_missing_xyz"):
        locate("outer.VALUE")


def test_reload_picks_up_an_edit_several_levels_deep(scratch, tmp_path):
    scratch({"deep/__init__.py": "", "deep/sub.py": "class C:\n    attr = 1\n"})
    assert locate("deep.sub.C.attr", reload=True) == 1
    source = tmp_path / "deep" / "sub.py"
    source.write_text("class C:\n    attr = 2\n")
    _newer_than_bytecode(source)

    assert locate("deep.sub.C.attr") == 1
    assert locate("deep.sub.C.attr", reload=True) == 2


def _newer_than_bytecode(source: Path) -> None:
    """CPython skips a recompile when the source mtime still matches the .pyc."""
    stat = source.stat()
    os.utime(source, (stat.st_atime, stat.st_mtime + 2))
