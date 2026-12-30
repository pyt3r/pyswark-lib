import pytest
from pydantic import ValidationError
from pyswark.gluedb.container import SimpleContainer
from pyswark.lib.pydantic import base

from gluedb.container.helpers import buildSimpleContainer


class ModelD(base.BaseModel):
    d: int = 1


@pytest.fixture
def simple(tmp_path):
    return buildSimpleContainer(tmp_path)


def test_create_writes_sample_files(simple):
    container_path = simple.path

    assert container_path.is_dir()
    assert (container_path / "sample.db").exists()
    assert (container_path / "a.json").exists()
    assert (container_path / "b.json").exists()
    assert (container_path / "c.json").exists()


def test_simple_extracts_json_slots(simple):
    assert simple.names() == ["a", "b", "c", "d"]
    assert simple.extract("a")["key"] == "a"


def test_extract_before_post_raises_missing_file(simple):
    with pytest.raises(FileNotFoundError):
        simple.extract("d")


def test_post_writes_model_then_extract_round_trips(simple):
    payload = ModelD()

    simple.post(payload, "d")

    assert (simple.path / "d.pjson").exists()
    assert simple.extract("d") == payload


def test_post_unknown_name_raises(simple):
    with pytest.raises(ValueError, match="write handler not specified"):
        simple.post(ModelD(), "x")


def test_adding_a_slot_again_keeps_one_slot(tmp_path):
    container = SimpleContainer.create(tmp_path / "rerun.gluedbc")

    container.add_slot("uri.txt", format="txt")
    name = container.add_slot("uri.txt", format="txt")

    assert name == "uri"
    assert container.names() == ["uri"]


def test_add_slots_adds_every_slot(tmp_path):
    container = SimpleContainer.create(tmp_path / "batch.gluedbc")

    with pytest.raises(ValidationError):
        container.add_slots(["a.json", "b.json"], unknown=1)
    assert container.names() == []

    container.add_slots(["a.json", "b.json"])

    assert container.names() == ["a", "b"]


def test_membership_and_slot_path(simple):
    assert "a" in simple
    assert "x" not in simple
    assert simple.slot_path("a") == simple.path / "a.json"


def test_create_rejects_a_file_path(tmp_path):
    path = tmp_path / "not-a-dir"
    path.write_text("x")

    with pytest.raises(FileExistsError):
        SimpleContainer.create(path)
