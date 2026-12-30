import pytest
from pyswark.gluedb.container.builder import Simple
from pyswark.lib.pydantic import base

from gluedb.container.helpers import buildSimpleContainer


class ModelD(base.BaseModel):
    d: int = 1


@pytest.fixture
def simple_builder(tmp_path):
    return buildSimpleContainer(tmp_path)


def test_builder_creates_sample_files(simple_builder):
    container_path = simple_builder.path

    assert container_path.is_dir()
    assert (container_path / "sample.db").exists()
    assert (container_path / "a.json").exists()
    assert (container_path / "b.json").exists()
    assert (container_path / "c.json").exists()


def test_simple_extracts_json_slots(simple_builder):
    simple = simple_builder.asContainer()

    assert simple.getNames() == ["a", "b", "c", "d"]
    assert simple.extract("a")["key"] == "a"


def test_extract_before_post_raises_missing_file(simple_builder):
    simple = simple_builder.asContainer()

    with pytest.raises(FileNotFoundError):
        simple.extract("d")


def test_post_writes_model_then_extract_round_trips(simple_builder):
    simple = simple_builder.asContainer()
    payload = ModelD()

    simple.post(payload, "d")

    assert (simple_builder.path / "d.pjson").exists()
    assert simple.extract("d") == payload


def test_post_unknown_name_raises(simple_builder):
    simple = simple_builder.asContainer()

    with pytest.raises(ValueError, match="write handler not specified"):
        simple.post(ModelD(), "x")


def test_post_io_second_put_keeps_the_same_slot(tmp_path):
    slot = Simple(path=tmp_path / "rerun.gluedbc")

    slot.postIo("uri.txt", datahandler="txt")
    slot.postIo("uri.txt", datahandler="txt")

    assert slot.getNames() == ["uri"]


def test_post_obj_unknown_name_raises(tmp_path):
    slot = Simple(path=tmp_path / "empty.gluedbc")

    with pytest.raises(ValueError, match="not found in container"):
        slot.postObj({"x": 1}, "missing")


def test_builder_rejects_a_file_path(tmp_path):
    path = tmp_path / "not-a-dir"
    path.write_text("x")

    with pytest.raises(ValueError, match="is not a directory"):
        Simple(path=path)
