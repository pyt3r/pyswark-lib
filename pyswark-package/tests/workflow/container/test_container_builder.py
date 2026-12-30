from typing import ClassVar

import pytest
from pyswark.lib.pydantic import base
from pyswark.workflow.container import builder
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


def test_state_builder_creates_valid_state_container(tmp_path):
    state = builder.State(path=tmp_path / "state.gluedbc")

    state.postInput("uri.txt", "file:///tmp/schedule.html")
    state.postOutput("clean.pjson", OutputModel(clean=7))
    container = state.asContainer()

    assert container.inputs.extract("uri") == "file:///tmp/schedule.html"
    assert container.outputs.extract("clean") == OutputModel(clean=7)


def test_state_post_from_state_schema(tmp_path):
    schema = _noop_workflow().getStateSchema()
    state = builder.State(path=tmp_path / "state.gluedbc")

    state.postFromStateSchema(
        schema,
        input_objects={"uri": "file:///tmp/schedule.html"},
        output_objects={"clean": OutputModel(clean=9)},
    )
    container = state.asContainer()

    assert container.inputs.extract("uri") == "file:///tmp/schedule.html"
    assert container.outputs.extract("clean") == OutputModel(clean=9)


def test_state_post_from_state_schema_honors_uri_overrides(tmp_path):
    schema = _noop_workflow().getStateSchema()
    state = builder.State(path=tmp_path / "state.gluedbc")

    state.postFromStateSchema(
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
    state = builder.State(path=tmp_path / "state.gluedbc")

    state.postFromStateSchema(schema, input_objects={"uri": {"v": 1}})

    assert (tmp_path / "state.gluedbc" / "inputs.gluedbc" / "uri.json").exists()
    assert state.asContainer().inputs.extract("uri") == {"v": 1}


def test_state_post_from_state_schema_uses_default_suffix_when_schema_io_disabled(tmp_path):
    schema = StateSchema(requiredInputs=["uri"], producesOutputs=["clean"])
    state = builder.State(path=tmp_path / "state.gluedbc")

    state.postFromStateSchema(schema, input_suffix=".json", output_suffix="")

    assert "uri" in state.inputs.getNames()
    assert "clean" in state.outputs.getNames()


def test_state_builder_rejects_overlapping_input_and_output_names(tmp_path):
    state = builder.State(path=tmp_path / "state.gluedbc")
    state.postInput("shared.json", {"v": 1})
    state.postOutput("shared.pjson")

    with pytest.raises(ValueError, match="common names"):
        state.validate()


def test_state_ensure_output_slots_adds_missing_outputs(tmp_path):
    schema = _noop_workflow().getStateSchema()
    state = builder.State(path=tmp_path / "state.gluedbc")
    state.postFromStateSchema(schema, input_objects={"uri": "file:///tmp/schedule.html"})
    extra = StateSchema(
        requiredInputs=[],
        producesOutputs=["clean", "extra"],
        ioBySlot=schema.ioBySlot,
    )

    state.ensureOutputSlots(extra)

    assert set(state.outputs.getNames()) == {"clean", "extra"}
    state.ensureOutputSlots(extra)
    assert set(state.outputs.getNames()) == {"clean", "extra"}


def test_workflow_post_from_state_schema_requires_workflow_or_schema(tmp_path):
    workflow = builder.Workflow(path=tmp_path / "example-workflow.gluedbc")

    with pytest.raises(TypeError, match="workflow or schema"):
        workflow.postFromStateSchema()


def test_frames_builder_creates_valid_frames_container(tmp_path):
    frames = builder.Frames(path=tmp_path / "frames.gluedbc")
    for name in "012":
        frames.postIo(f"{name}.pjson")

    container = frames.asContainer()

    assert container.getNames() == ["0", "1", "2"]


def test_frames_post_frames_creates_one_slot_per_step(tmp_path):
    frames = builder.Frames(path=tmp_path / "frames.gluedbc")

    frames.postFrames(_noop_workflow())

    assert frames.getNames() == ["0"]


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
    frames = builder.Frames(path=tmp_path / "frames.gluedbc")
    frames.postIo("0.pjson")
    before = frames.ioHub.get("0")

    frames.ensureFrameSlots(workflow_model)

    assert sorted(frames.getNames()) == ["0", "1"]
    assert frames.ioHub.get("0") == before


def test_workflow_builder_defers_frames_to_executable(tmp_path):
    workflow_model = _noop_workflow()
    workflow = builder.Workflow(path=tmp_path / "example-workflow.gluedbc")

    workflow.postFromStateSchema(
        workflow_model,
        input_objects={"uri": "file:///tmp/schedule.html"},
        output_objects={"clean": OutputModel(clean=7)},
    )
    workflow.postWorkflow(workflow_model)

    assert workflow.ioHub.get("frames") is not None
    assert builder.Frames(path=workflow.path / "frames.gluedbc").getNames() == []

    container = Executable(path=workflow.path)
    clean = container.getStateContainer().outputs.extract("clean")
    assert container.getWorkflow().steps[0].model == workflow_model.steps[0].model
    assert container.getStateContainer().inputs.extract("uri") == "file:///tmp/schedule.html"
    assert clean.clean == 7
    assert type(clean).__name__ == "OutputModel"
    assert container.getFramesContainer().getNames() == ["0"]


def test_workflow_builder_as_container_requires_posted_workflow(tmp_path):
    workflow = builder.Workflow(path=tmp_path / "example-workflow.gluedbc")
    workflow.postInput("uri.txt", "file:///tmp/schedule.html")
    workflow.postOutput("clean.pjson")

    with pytest.raises(ValueError, match="workflow not found"):
        workflow.asContainer()
