import pytest
from pyswark.lib.pydantic import ser_des
from pyswark.workflow.state import State
from pyswark.workflow.step import Step
from pyswark.workflow.step.model import StepModel
from pyswark.workflow.step.rename import (
    StateRenameModel,
    buildStateRenameStep,
    isStateRenameModel,
)
from pyswark.workflow.workflow import Workflow, resolveAppendMapping


class ProduceA(StepModel):
    def execute(self):
        return self.Return({"a": 1})


class ConsumeAProduceB(StepModel):
    a: int

    def execute(self):
        return self.Return({"b": self.a + 1})


class ConsumeXProduceY(StepModel):
    x: int

    def execute(self):
        return self.Return({"y": self.x * 2})


class ConsumeBProduceC(StepModel):
    b: int

    def execute(self):
        return self.Return({"c": self.b + 10})


def _left() -> Workflow:
    return Workflow(
        steps=[
            Step(model=ProduceA, inputs={}, outputs={"a": "left.a"}),
            Step(
                model=ConsumeAProduceB,
                inputs={"left.a": "a"},
                outputs={"b": "left.b"},
            ),
        ]
    )


def _right_same_name() -> Workflow:
    return Workflow(
        steps=[
            Step(
                model=ConsumeBProduceC,
                inputs={"left.b": "b"},
                outputs={"c": "right.c"},
            ),
        ]
    )


def _right_renamed() -> Workflow:
    return Workflow(
        steps=[
            Step(
                model=ConsumeXProduceY,
                inputs={"renamed.x": "x"},
                outputs={"y": "right.y"},
            ),
        ]
    )


def test_resolve_append_mapping_same_name_needs_no_bridge():
    assert resolveAppendMapping(_left(), _right_same_name(), None) == {}


def test_append_same_name_omits_rename_step():
    combined = _left().appendWorkflow(_right_same_name())

    assert len(combined.steps) == 3
    assert not any(isStateRenameModel(s.model) for s in combined.steps)


def test_append_same_name_schema():
    combined = _left().appendWorkflow(_right_same_name())
    schema = combined.getStateSchema()

    assert schema.requiredInputs == []
    assert schema.producesOutputs == ["left.a", "left.b", "right.c"]


def test_resolve_append_mapping_requires_explicit_rename():
    with pytest.raises(ValueError, match="renamed.x"):
        resolveAppendMapping(_left(), _right_renamed(), None)


def test_append_with_rename_inserts_bridge_step():
    combined = _left().appendWorkflow(
        _right_renamed(),
        mapping={"left.b": "renamed.x"},
    )

    assert len(combined.steps) == 4
    bridge = combined.steps[2]
    assert isStateRenameModel(bridge.model)
    assert bridge.renameMapping == {"left.b": "renamed.x"}


def test_append_with_rename_schema():
    combined = _left().appendWorkflow(
        _right_renamed(),
        mapping={"left.b": "renamed.x"},
    )
    schema = combined.getStateSchema()

    assert schema.requiredInputs == []
    assert "renamed.x" in schema.producesOutputs
    assert "right.y" in schema.producesOutputs


def test_append_unknown_source_raises():
    with pytest.raises(ValueError, match="missing"):
        _left().appendWorkflow(
            _right_renamed(),
            mapping={"missing": "renamed.x"},
        )


def test_append_mapping_rejects_two_sources_for_one_target():
    with pytest.raises(ValueError, match="multiple sources"):
        resolveAppendMapping(
            _left(),
            _right_renamed(),
            {"left.a": "renamed.x", "left.b": "renamed.x"},
        )


def test_append_to_json_round_trip_with_rename():
    combined = _left().appendWorkflow(
        _right_renamed(),
        mapping={"left.b": "renamed.x"},
    )

    restored = ser_des.fromJson(combined.toJson())

    assert restored == combined
    assert isStateRenameModel(restored.steps[2].model)


def test_build_state_rename_step_executes_passthrough():
    step = buildStateRenameStep({"src": "dst"})
    frame = step.createFrame(0)
    state = State(backend={"src": 42}, mutable=True)

    outputs, error = frame.execute(state)

    assert error is None
    assert outputs == {"dst": 42}


def test_build_state_rename_step_requires_mapping():
    with pytest.raises(ValueError, match="non-empty mapping"):
        buildStateRenameStep({})


def test_validate_accepts_rename_step_with_matching_outputs():
    workflow = Workflow(
        steps=[
            Step(
                model=StateRenameModel,
                inputs={"src": "src"},
                outputs={"dst": "dst"},
                renameMapping={"src": "dst"},
            ),
        ]
    )

    workflow.validate(State(backend={"src": 1}))


def test_state_rename_model_validation_requires_mapping():
    workflow = Workflow(
        steps=[
            Step(
                model=StateRenameModel,
                inputs={},
                outputs={},
            ),
        ]
    )

    with pytest.raises(ValueError, match="renameMapping"):
        workflow.validate(State(backend={}))


def test_is_state_rename_model_false_for_unknown_path():
    assert not isStateRenameModel("missing.module.NoSuchModel")


def test_state_rename_model_declares_no_parsed_outputs():
    assert StateRenameModel.getModelOutputs() == []
