import io
from contextlib import redirect_stdout

import pytest
from pyswark.gluedb.container.base import BaseContainer

from gluedb.container.helpers import buildSimpleContainer


class StubContainer(BaseContainer):
    def getNames(self):
        return self.ioHub.getNames()

    def extract(self, name):
        raise NotImplementedError

    def post(self, obj, name):
        raise NotImplementedError


def test_writes_gluedb_when_missing_and_hub_given(tmp_path):
    simple = buildSimpleContainer(tmp_path)
    container_path = simple.path
    gluedb_path = container_path / "sample.db"
    gluedb_path.unlink()

    base = StubContainer(path=container_path, ioHub=simple.ioHub)

    assert gluedb_path.exists()
    assert base.getNames() == ["a", "b", "c", "d"]


def test_reads_gluedb_when_present_and_hub_not_given(tmp_path):
    simple = buildSimpleContainer(tmp_path)
    container_path = simple.path
    first = StubContainer(path=container_path, ioHub=simple.ioHub)

    second = StubContainer(path=container_path)

    assert second.getNames() == first.getNames()


def test_invalid_extra_names_raise(tmp_path):
    simple = buildSimpleContainer(tmp_path)
    container_path = simple.path
    StubContainer(path=container_path, ioHub=simple.ioHub)
    (container_path / "unexpected.json").write_text("{}")

    with pytest.raises(ValueError, match="extra names found"):
        StubContainer(path=container_path)


def test_duplicate_slot_names_raise(tmp_path):
    simple = buildSimpleContainer(tmp_path)
    container_path = simple.path
    StubContainer(path=container_path, ioHub=simple.ioHub)
    (container_path / "a.txt").write_text("dup")

    with pytest.raises(ValueError, match="duplicate names found"):
        StubContainer(path=container_path)


def test_missing_hub_file_raises(tmp_path):
    container_path = tmp_path / "empty.gluedbc"
    container_path.mkdir()

    with pytest.raises(ValueError, match="not found"):
        StubContainer(path=container_path)


def test_missing_container_path_raises(tmp_path):
    with pytest.raises(ValueError, match="does not exist"):
        StubContainer(path=tmp_path / "missing.gluedbc")


def test_container_path_must_be_a_directory(tmp_path):
    path = tmp_path / "file.gluedbc"
    path.write_text("x")

    with pytest.raises(ValueError, match="is not a directory"):
        StubContainer(path=path)


def test_reserved_container_name_raises(tmp_path):
    simple = buildSimpleContainer(tmp_path)
    base = StubContainer(path=simple.path, ioHub=simple.ioHub)

    with pytest.raises(ValueError, match="is reserved"):
        base.validateContainerName(["sample"])


def test_teardown_removes_the_container_tree(tmp_path):
    simple = buildSimpleContainer(tmp_path)
    base = StubContainer(path=simple.path, ioHub=simple.ioHub)

    base.tearDown()

    assert not simple.path.exists()


def test_tree_prints_box_drawing_structure(tmp_path):
    simple = buildSimpleContainer(tmp_path)
    base = StubContainer(path=simple.path, ioHub=simple.ioHub)
    nested = simple.path / "nested"
    nested.mkdir()
    (nested / "child.txt").write_text("x")
    stream = io.StringIO()

    with redirect_stdout(stream):
        base.tree()

    output = stream.getvalue()
    assert "sample.gluedbc/" in output
    assert "├── a.json" in output
    assert "└── sample.db" in output
    assert "nested/" in output
    assert "child.txt" in output
