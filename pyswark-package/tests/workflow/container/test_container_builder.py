from typing import ClassVar

import pytest
from pyswark.lib.pydantic import base
from pyswark.workflow.container.frames import FramesContainer
from pyswark.workflow.container.state import StateContainer
from pyswark.workflow.container.workflow import WorkflowContainer
from pyswark.workflow.executable.executable import Executable
from pyswark.workflow.step import Step, StepModel
from pyswark.workflow.step.model import IODef
from pyswark.workflow.workflow import StateSchema, Workflow


class OutputModel(base.BaseModel):
    clean: int


class NoopModel(StepModel):
    uri: str

    ioDefs: ClassVar[dict[str, IODef]] = {
        "uri": IODef(extension="txt"),
    }

    def execute(self):
        return self.Return({"clean": OutputModel(clean=len(self.uri))})


def _noop_workflow():
    return Workflow(
        steps=[
            Step(
                model="workflow.container.test_container_builder.NoopModel",
                inputs={"uri": "uri"},
                outputs={"clean": "clean"},
            )
        ]
    )


def test_state_create_creates_valid_state_container(tmp_path):
    state = StateContainer.create(tmp_path / "state.gluedbc")

    state.add_input("uri.txt", "file:///tmp/schedule.html")
    state.add_output("clean.pjson", OutputModel(clean=7))

    assert state.inputs.extract("uri") == "file:///tmp/schedule.html"
    assert state.outputs.extract("clean") == OutputModel(clean=7)


def test_state_post_from_state_schema(tmp_path):
    schema = _noop_workflow().getStateSchema()
    state = StateContainer.create(tmp_path / "state.gluedbc")

    state.add_schema_slots(
        schema,
        input_objects={"uri": "file:///tmp/schedule.html"},
        output_objects={"clean": OutputModel(clean=9)},
    )

    assert state.inputs.extract("uri") == "file:///tmp/schedule.html"
    assert state.outputs.extract("clean") == OutputModel(clean=9)


def test_state_post_from_state_schema_honors_uri_overrides(tmp_path):
    schema = _noop_workflow().getStateSchema()
    state = StateContainer.create(tmp_path / "state.gluedbc")

    state.add_schema_slots(
        schema,
        input_uris={"uri": "uri.txt"},
        output_uris={"clean": "clean.pjson"},
        input_objects={"uri": "file:///tmp/schedule.html"},
        output_objects={"clean": OutputModel(clean=9)},
    )

    assert (tmp_path / "state.gluedbc" / "inputs.gluedbc" / "uri.txt").exists()


def test_state_post_from_state_schema_passes_iodef_datahandler(tmp_path):
    schema = StateSchema(
        requiredInputs=["uri"],
        producesOutputs=[],
        ioBySlot={"uri": IODef(extension="json", datahandler="json")},
    )
    state = StateContainer.create(tmp_path / "state.gluedbc")

    state.add_schema_slots(schema, input_objects={"uri": {"v": 1}})

    assert (tmp_path / "state.gluedbc" / "inputs.gluedbc" / "uri.json").exists()
    assert state.inputs.extract("uri") == {"v": 1}


def test_state_post_from_state_schema_uses_default_suffix_when_schema_io_disabled(tmp_path):
    schema = StateSchema(requiredInputs=["uri"], producesOutputs=["clean"])
    state = StateContainer.create(tmp_path / "state.gluedbc")

    state.add_schema_slots(schema, input_suffix=".json", output_suffix="")

    assert "uri" in state.inputs.names()
    assert "clean" in state.outputs.names()


def test_state_create_rejects_overlapping_input_and_output_names(tmp_path):
    state = StateContainer.create(tmp_path / "state.gluedbc")
    state.add_input("shared.json", {"v": 1})
    state.add_output("shared.pjson")

    with pytest.raises(ValueError, match="common names"):
        state.validate()


def test_state_ensure_output_slots_adds_missing_outputs(tmp_path):
    schema = _noop_workflow().getStateSchema()
    state = StateContainer.create(tmp_path / "state.gluedbc")
    state.add_schema_slots(schema, input_objects={"uri": "file:///tmp/schedule.html"})
    extra = StateSchema(
        requiredInputs=[],
        producesOutputs=["clean", "extra"],
        ioBySlot=schema.ioBySlot,
    )

    state.ensure_output_slots(extra)

    assert set(state.outputs.names()) == {"clean", "extra"}
    state.ensure_output_slots(extra)
    assert set(state.outputs.names()) == {"clean", "extra"}


def test_workflow_post_from_state_schema_requires_workflow_or_schema(tmp_path):
    workflow = WorkflowContainer.create(tmp_path / "example-workflow.gluedbc")

    with pytest.raises(TypeError, match="workflow or schema"):
        workflow.add_schema_slots()


def test_frames_create_creates_valid_frames_container(tmp_path):
    frames = FramesContainer.create(tmp_path / "frames.gluedbc")
    for name in "012":
        frames.add_slot(f"{name}.pjson")


    assert frames.names() == ["0", "1", "2"]


def test_frames_ensure_frame_slots_creates_one_slot_per_step(tmp_path):
    frames = FramesContainer.create(tmp_path / "frames.gluedbc")

    frames.ensure_frame_slots(_noop_workflow())

    assert frames.names() == ["0"]


def test_frames_ensure_frame_slots_adds_missing_indices(tmp_path):
    workflow_model = Workflow(
        steps=[
            Step(
                model="workflow.container.test_container_builder.NoopModel",
                inputs={"uri": "uri"},
                outputs={"clean": "clean"},
            ),
            Step(
                model="workflow.container.test_container_builder.NoopModel",
                inputs={"clean": "uri"},
                outputs={"clean": "clean2"},
            ),
        ]
    )
    frames = FramesContainer.create(tmp_path / "frames.gluedbc")
    frames.add_slot("0.pjson")
    before = frames.ioHub.get("0")

    frames.ensure_frame_slots(workflow_model)

    assert sorted(frames.names()) == ["0", "1"]
    assert frames.ioHub.get("0") == before


def test_workflow_create_defers_frames_to_executable(tmp_path):
    workflow_model = _noop_workflow()
    workflow = WorkflowContainer.create(tmp_path / "example-workflow.gluedbc")

    workflow.add_schema_slots(
        workflow_model,
        input_objects={"uri": "file:///tmp/schedule.html"},
        output_objects={"clean": OutputModel(clean=7)},
    )
    workflow.set_workflow(workflow_model)

    assert workflow.ioHub.get("frames") is not None
    assert FramesContainer.create(workflow.path / "frames.gluedbc").names() == []

    container = Executable(path=workflow.path)
    clean = container.getStateContainer().outputs.extract("clean")
    assert container.getWorkflow().steps[0].model == workflow_model.steps[0].model
    assert container.getStateContainer().inputs.extract("uri") == "file:///tmp/schedule.html"
    assert clean.clean == 7
    assert type(clean).__name__ == "OutputModel"
    assert container.getFramesContainer().names() == ["0"]


def test_opening_a_workflow_container_requires_a_workflow(tmp_path):
    workflow = WorkflowContainer.create(tmp_path / "example-workflow.gluedbc")
    workflow.add_input("uri.txt", "file:///tmp/schedule.html")
    workflow.add_output("clean.pjson")

    with pytest.raises(ValueError, match="workflow not found"):
        WorkflowContainer(path=workflow.path)
