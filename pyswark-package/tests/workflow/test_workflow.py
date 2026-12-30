from typing import ClassVar

import pytest
from pyswark.lib.pydantic import ser_des
from pyswark.workflow.state import State
from pyswark.workflow.step import Step
from pyswark.workflow.step.model import IODef, StepModel
from pyswark.workflow.step.rename import StateRenameModel
from pyswark.workflow.workflow import StateSchema, Workflow


class AddModel(StepModel):
    a: int
    b: int

    def execute(self):
        return self.Return({"c": self.a + self.b})


class DoubleModel(StepModel):
    c: int

    def execute(self):
        return self.Return({"d": self.c * 2})


class IoTaggedModel(StepModel):
    x: int

    ioDefs: ClassVar[dict[str, IODef]] = {
        "x": IODef(extension="csv"),
        "y": IODef(extension="yaml"),
    }

    def execute(self):
        return self.Return({"y": self.x})


class _VersionedOutputsPayload(StepModel):
    __MODEL_URI__ = "tests.workflow.test_workflow.VersionedOutputsAnchor"
    a: int
    b: int


class VersionedOutputsAnchor(_VersionedOutputsPayload):
    __VERSION__ = 0

    ioDefs: ClassVar[dict[str, IODef]] = {
        "a": IODef(extension="pjson"),
        "b": IODef(extension="pjson"),
        "c": IODef(extension="pjson"),
    }

    def execute(self):
        return self.Return({"c": self.a + self.b})


class VersionedOutputsV1(_VersionedOutputsPayload):
    __VERSION__ = 1

    ioDefs: ClassVar[dict[str, IODef]] = {
        "a": IODef(extension="pjson"),
        "b": IODef(extension="pjson"),
        "c": IODef(extension="pjson"),
        "extra": IODef(extension="html"),
    }

    def execute(self):
        return self.Return({"c": self.a + self.b, "extra": "x"})


ANCHOR_PATH = f"{VersionedOutputsAnchor.__module__}.{VersionedOutputsAnchor.__qualname__}"


def _add_step():
    return Step(
        model=AddModel,
        inputs={"external.a": "a", "external.b": "b"},
        outputs={"c": "external.c"},
    )


def _add_workflow():
    return Workflow(steps=[_add_step()])


def test_steps_accepts_single_step_or_list():
    step = _add_step()

    workflow_single = Workflow(steps=step)
    workflow_list = Workflow(steps=[step])

    assert len(workflow_single.steps) == 1
    assert len(workflow_list.steps) == 1
    assert isinstance(workflow_single.steps[0], Step)
    assert isinstance(workflow_list.steps[0], Step)


def test_add_step_appends_step():
    workflow = _add_workflow()
    step1 = Step(
        model=AddModel,
        inputs={"external.x": "a", "external.y": "b"},
        outputs={"c": "external.z"},
    )

    workflow.addStep(step1)

    assert len(workflow.steps) == 2
    assert workflow.steps[-1] is step1


def test_add_step_accepts_dict():
    workflow = _add_workflow()
    step_dict = {
        "model": AddModel,
        "inputs": {"external.x": "a", "external.y": "b"},
        "outputs": {"c": "external.z"},
    }

    workflow.addStep(step_dict)

    assert isinstance(workflow.steps[-1], Step)


def test_get_state_schema_returns_required_inputs_and_outputs():
    schema = _add_workflow().getStateSchema()

    assert isinstance(schema, StateSchema)
    assert schema.requiredInputs == ["external.a", "external.b"]
    assert schema.producesOutputs == ["external.c"]
    assert schema.ioBySlot["external.a"].extension == "pjson"
    assert schema.ioBySlot["external.c"].extension == "pjson"


def test_get_state_schema_io_by_slot_from_io_defs():
    workflow = Workflow(
        steps=[
            Step(
                model=IoTaggedModel,
                inputs={"state_x": "x"},
                outputs={"y": "state_y"},
            ),
        ]
    )

    schema = workflow.getStateSchema()

    assert schema.requiredInputs == ["state_x"]
    assert schema.producesOutputs == ["state_y"]
    assert schema.ioBySlot["state_x"].extension == "csv"
    assert schema.ioBySlot["state_y"].extension == "yaml"


def test_state_schema_json_round_trip():
    schema = _add_workflow().getStateSchema()

    assert ser_des.fromJson(schema.toJson()) == schema


def test_get_state_schema_excludes_upstream_dependencies():
    workflow = Workflow(
        steps=[
            Step(
                model=AddModel,
                inputs={"external.a": "a", "external.b": "b"},
                outputs={"c": "shared.c"},
            ),
            Step(
                model=DoubleModel,
                inputs={"shared.c": "c"},
                outputs={"d": "external.d"},
            ),
        ]
    )

    schema = workflow.getStateSchema()

    assert schema.requiredInputs == ["external.a", "external.b"]
    assert schema.producesOutputs == ["shared.c", "external.d"]


def test_state_schema_validate_raises_for_missing_inputs():
    schema = _add_workflow().getStateSchema()

    with pytest.raises(ValueError, match="missing required inputs"):
        schema.validate(State(backend={"external.a": 1}))


def test_reduce_state_filters_to_required_inputs():
    state = State(
        backend={"external.a": 1, "external.b": 2, "external.c": 999},
        mutable=True,
    )

    reduced = _add_workflow().reduceState(state)

    assert reduced.backend == {"external.a": 1, "external.b": 2}


def test_reduce_state_accepts_plain_dict():
    schema = _add_workflow().getStateSchema()

    reduced = schema.reduce({"external.a": 1, "external.b": 2, "external.c": 9})

    assert reduced == {"external.a": 1, "external.b": 2}


def test_reduce_state_rejects_unsupported_state():
    schema = _add_workflow().getStateSchema()

    with pytest.raises(TypeError, match="filter"):
        schema.reduce(["external.a"])


def test_validate_raises_when_step_outputs_do_not_match_model_outputs():
    workflow = Workflow(
        steps=[
            Step(
                model=AddModel,
                inputs={"external.a": "a", "external.b": "b"},
                outputs={"wrong": "external.c"},
            )
        ]
    )

    with pytest.raises(ValueError, match="outputs mismatch"):
        workflow.validate(State(backend={"external.a": 1, "external.b": 2}))


def test_validate_raises_when_model_cannot_be_located():
    workflow = Workflow(
        steps=[
            Step(
                model="missing.module.NoSuchModel",
                inputs={"external.a": "a"},
                outputs={"c": "external.c"},
            )
        ]
    )

    with pytest.raises(ValueError, match="could not be located"):
        workflow.validate(State(backend={"external.a": 1}))


def test_validate_raises_when_model_is_not_a_step_model():
    workflow = Workflow(
        steps=[
            Step(
                model="pyswark.lib.pydantic.base.BaseModel",
                inputs={"external.a": "a"},
                outputs={"c": "external.c"},
            )
        ]
    )

    with pytest.raises(ValueError, match="must be a StepModel"):
        workflow.validate(State(backend={"external.a": 1}))


def test_validate_raises_when_unversioned_model_has_model_version():
    workflow = Workflow(
        steps=[
            Step(
                model=AddModel,
                modelVersion=1,
                inputs={"external.a": "a", "external.b": "b"},
                outputs={"c": "external.c"},
            )
        ]
    )

    with pytest.raises(ValueError, match="does not support modelVersion"):
        workflow.validate(State(backend={"external.a": 1, "external.b": 2}))


def test_validate_raises_when_rename_step_outputs_mismatch():
    workflow = Workflow(
        steps=[
            Step(
                model=StateRenameModel,
                inputs={"src": "src"},
                outputs={"wrong": "dst"},
                renameMapping={"src": "dst"},
            )
        ]
    )

    with pytest.raises(ValueError, match="rename outputs mismatch"):
        workflow.validate(State(backend={"src": 1}))


def test_state_schema_validate_accepts_dict_and_container_names():
    schema = _add_workflow().getStateSchema()

    schema.validate({"external.a": 1, "external.b": 2})


class _BackendOnly:
    def __init__(self):
        self.backend = {"external.a": 1, "external.b": 2}


def test_state_schema_validate_reads_backend_dict():
    schema = _add_workflow().getStateSchema()

    schema.validate(_BackendOnly())


def test_state_schema_validate_rejects_unsupported_state():
    schema = _add_workflow().getStateSchema()

    with pytest.raises(TypeError, match="getNames"):
        schema.validate(object())


def test_workflow_json_round_trip():
    workflow = _add_workflow()

    restored = ser_des.fromJson(workflow.toJson())

    assert restored == workflow


def test_validate_accepts_versioned_outputs_when_model_version_pinned():
    workflow = Workflow(
        steps=[
            Step(
                model=ANCHOR_PATH,
                modelVersion=1,
                inputs={"external.a": "a", "external.b": "b"},
                outputs={"c": "external.c", "extra": "external.extra"},
            )
        ]
    )

    workflow.validate(State(backend={"external.a": 1, "external.b": 2}))


def test_validate_raises_when_version_pin_outputs_mismatch():
    workflow = Workflow(
        steps=[
            Step(
                model=ANCHOR_PATH,
                modelVersion=0,
                inputs={"external.a": "a", "external.b": "b"},
                outputs={"c": "external.c", "extra": "external.extra"},
            )
        ]
    )

    with pytest.raises(ValueError, match="outputs mismatch"):
        workflow.validate(State(backend={"external.a": 1, "external.b": 2}))


def test_state_schema_iodefs_use_pinned_version():
    workflow = Workflow(
        steps=[
            Step(
                model=ANCHOR_PATH,
                modelVersion=1,
                inputs={"external.a": "a", "external.b": "b"},
                outputs={"c": "external.c", "extra": "external.extra"},
            )
        ]
    )

    schema = workflow.getStateSchema()

    assert schema.ioBySlot["external.extra"].extension == "html"
