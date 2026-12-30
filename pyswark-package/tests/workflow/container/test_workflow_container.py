import pytest
from pyswark.lib.pydantic import base
from pyswark.workflow.container.workflow import WorkflowContainer

from workflow.container.helpers import buildWorkflowContainer


class WorkflowMeta(base.BaseModel):
    name: str
    version: int


class Frame0(base.BaseModel):
    i: int


class OutputD(base.BaseModel):
    d: int


@pytest.fixture
def workflow_container(tmp_path):
    workflow_builder, _ = buildWorkflowContainer(
        tmp_path,
        workflow_obj=WorkflowMeta(name="example-workflow", version=1),
    )
    return WorkflowContainer(path=workflow_builder.path)


def test_layout_has_expected_nested_hubs(workflow_container):
    root = workflow_container.path

    assert (root / "example-workflow.db").exists()
    assert (root / "workflow.pjson").exists()
    assert (root / "state.gluedbc" / "state.db").exists()
    assert (root / "frames.gluedbc" / "frames.db").exists()


def test_after_builds_state_and_frames_containers(workflow_container):
    assert workflow_container.stateContainer is not None
    assert workflow_container.framesContainer is not None
    assert workflow_container.stateContainer.names() == ["a", "b", "c", "d"]
    assert workflow_container.framesContainer.names() == ["0", "1", "2"]


def test_validate_extracts_workflow_payload(workflow_container):
    data = workflow_container.workflow

    assert data.name == "example-workflow"
    assert data.version == 1


def test_post_frame_zero_and_output_d_round_trip(workflow_container):
    frame0 = Frame0(i=0)
    output_d = OutputD(d=7)

    workflow_container.framesContainer.postFrame(frame0)
    workflow_container.stateContainer.post(output_d, "d")

    assert workflow_container.framesContainer.extract("0") == frame0
    assert workflow_container.stateContainer.extract("d") == output_d


def test_missing_workflow_record_raises(tmp_path):
    bad_workflow = WorkflowContainer.create(tmp_path / "bad" / "example-workflow.gluedbc")

    with pytest.raises(ValueError, match="workflow not found"):
        WorkflowContainer(path=bad_workflow.path)


def test_workflow_container_reaches_state_slots(workflow_container):
    workflow_container.post(OutputD(d=3), "d")

    assert "d" in workflow_container
    assert workflow_container.names() == ["a", "b", "c", "d"]
    assert workflow_container.extract("d") == OutputD(d=3)
    assert workflow_container.slot_path("d").name == "d.pjson"


def test_tear_down_closes_nested_connections(workflow_container):
    nested = workflow_container.stateContainer.inputs

    workflow_container.tear_down()

    assert nested.ioHub._store is None
    assert not workflow_container.path.exists()
