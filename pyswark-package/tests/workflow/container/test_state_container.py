import pytest
from pyswark.core.io import api
from pyswark.lib.pydantic import base
from pyswark.workflow.container.state import StateContainer

from workflow.container.helpers import buildStateContainer


class ModelD(base.BaseModel):
    d: int = 1


@pytest.fixture
def state_builder(tmp_path):
    return buildStateContainer(tmp_path)


@pytest.fixture
def state(state_builder):
    return state_builder.asContainer()


def test_layout_has_state_hub_and_nested_gluedb(state_builder):
    root = state_builder.path

    assert (root / "state.db").exists()
    assert (root / "inputs.gluedbc" / "inputs.db").exists()
    assert (root / "outputs.gluedbc" / "outputs.db").exists()
    hub = api.read(root / "state.db")
    assert set(hub.getNames()) == {"inputs", "outputs"}


def test_validation_rejects_overlapping_names(tmp_path):
    overlap_state = buildStateContainer(tmp_path / "overlap", output_names="ad")

    with pytest.raises(ValueError, match="common names"):
        StateContainer(path=overlap_state.path)


def test_extract_input_side(state):
    assert state.extract("a")["key"] == "a"


def test_extract_unknown_raises(state):
    with pytest.raises(ValueError, match="not found"):
        state.extract("missing")


def test_post_unknown_raises(state):
    with pytest.raises(ValueError, match="not found"):
        state.post(ModelD(), "missing")


def test_post_and_extract_input_side(tmp_path):
    builder_state = buildStateContainer(tmp_path, input_names="")
    builder_state.postInput("a.json")
    state = builder_state.asContainer()
    payload = {"key": "a", "v": 99}

    state.post(payload, "a")

    assert state.extract("a")["v"] == 99


def test_post_and_extract_output_side(state):
    d = ModelD()

    state.post(d, "d")

    assert state.extract("d") == d
