import json

import pytest
from pyswark.core.models import primitive
from pyswark.util.execution import ExecutionStatus
from pyswark.workflow.execution_context import NullExecutionContext
from pyswark.workflow.state import State
from pyswark.workflow.step import ModelFrame, Step, StepFrame
from pyswark.workflow.step.rename import StateRenameModel
from pyswark.workflow.test_support import RaisingStepModel

from workflow.step.helpers import AddModel, ContextModel, VersionedAnchor

ANCHOR_PATH = f"{VersionedAnchor.__module__}.{VersionedAnchor.__qualname__}"


def _add_step(**kwargs):
    return Step(
        model=AddModel,
        inputs={"external.a": "a", "external.b": "b"},
        outputs={"c": "external.c"},
        **kwargs,
    )


def _versioned_step(**kwargs):
    return Step(
        model=ANCHOR_PATH,
        inputs={"external.a": "a", "external.b": "b"},
        outputs={"c": "external.c", "tag": "external.tag"},
        **kwargs,
    )


def test_step_mappings_are_exposed():
    step = _add_step()

    assert step.getStepInputs() == ["external.a", "external.b"]
    assert step.getModelInputs() == ["a", "b"]
    assert step.getModelOutputs() == ["c"]
    assert step.getStepOutputs() == ["external.c"]


def test_create_frame_populates_io_names():
    frame = _add_step().createFrame(i="3")

    assert isinstance(frame, StepFrame)
    assert frame.i == "3"
    assert frame.inputs == ["external.a", "external.b"]
    assert frame.outputs == ["external.c"]


def test_execute_maps_state_to_model_and_back():
    frame = _add_step().createFrame(i="0")
    state = State(backend={"external.a": 10, "external.b": 20})

    outputs, error = frame.execute(state)

    assert error is None
    assert outputs == {"external.c": 30}


def test_execute_unwraps_primitive_state_inputs():
    frame = _add_step().createFrame(i="0")
    state = State(
        backend={
            "external.a": primitive.Int(10),
            "external.b": primitive.Int(20),
        }
    )

    outputs, error = frame.execute(state)

    assert error is None
    assert outputs == {"external.c": 30}


def test_execute_tracks_execution_metrics():
    frame = _add_step().createFrame(i="0")
    state = State(backend={"external.a": 10, "external.b": 20})

    frame.execute(state)

    assert frame.executionMetrics is not None
    assert frame.executionMetrics.elapsedSeconds >= 0.0
    assert frame.executionMetrics.peakMemoryGiB >= 0.0


def test_execute_persists_frame_summary_in_logs():
    frame = _add_step().createFrame(i="0")
    state = State(backend={"external.a": 10, "external.b": 20})

    frame.execute(state)

    messages = [r.message for r in frame.executionMetrics.logs]
    assert messages[0] == (
        "Frame execution starting: (i=0, step=Step, model=AddModel, modelVersion=None)"
    )
    assert messages[-1].startswith("Frame executed with status=SUCCESS")
    assert not any("Frame execution failed:" in m for m in messages)


def test_execute_captures_runtime_error_in_logs():
    step = Step(
        model=RaisingStepModel,
        inputs={"external.a": "a", "external.b": "b"},
        outputs={"c": "external.c"},
    )
    frame = step.createFrame(i="0")
    state = State(backend={"external.a": {"v": 1}, "external.b": {"v": 2}})

    outputs, error = frame.execute(state)

    assert outputs is None
    assert isinstance(error, ValueError)
    messages = [r.message for r in frame.executionMetrics.logs]
    assert "Frame execution failed: ValueError: boom" in messages
    error_records = [
        r for r in frame.executionMetrics.logs if r.message.startswith("Frame execution failed:")
    ]
    assert len(error_records) == 1
    assert error_records[0].level == "ERROR"


def test_get_execution_summary_matches_frame_after_execute():
    frame = _add_step().createFrame(i="0")
    state = State(backend={"external.a": 10, "external.b": 20})
    frame.execute(state)

    summary = frame.getExecutionSummary()

    assert set(summary) == {
        "i",
        "step",
        "model",
        "modelVersion",
        "effectiveModelVersion",
        "status",
        "cacheHit",
        "elapsedSeconds",
        "peakMemoryGiB",
        "logLineCount",
        "dateCompleted",
    }
    assert not summary["cacheHit"]
    assert summary["i"] == "0"
    assert summary["step"] == "Step"
    assert summary["model"] == "AddModel"
    assert summary["modelVersion"] is None
    assert summary["effectiveModelVersion"] is None
    assert summary["status"] == ExecutionStatus.SUCCESS
    assert summary["elapsedSeconds"] == frame.executionMetrics.elapsedSeconds
    assert summary["peakMemoryGiB"] == frame.executionMetrics.peakMemoryGiB
    assert summary["dateCompleted"] == frame.executionMetrics.dateCompleted
    assert isinstance(summary["dateCompleted"], str)


def test_rename_raises_on_length_mismatch():
    frame = _add_step().createFrame(i="0")

    with pytest.raises(AssertionError, match="same length"):
        frame._rename({"external.a": 1}, {"external.a": "a", "external.b": "b"})


def test_create_from_step_uses_model_names():
    step = _add_step()

    model_frame = ModelFrame.createFromStep(step)

    assert model_frame.model == step.model
    assert model_frame.inputs == ["a", "b"]
    assert model_frame.outputs == ["c"]


def test_model_frame_execute_filters_to_declared_outputs():
    model_frame = ModelFrame.createFromStep(_add_step())

    result = model_frame.execute({"a": 2, "b": 4})

    assert result == {"c": 6}


def test_model_frame_execute_unwraps_primitive_inputs():
    model_frame = ModelFrame.createFromStep(_add_step())

    result = model_frame.execute(
        {
            "a": primitive.Int(10),
            "b": primitive.Int(20),
        }
    )

    assert result == {"c": 30}


def test_step_model_version_round_trip_json():
    step = _versioned_step()

    restored = Step(**json.loads(step.model_dump_json()))

    assert restored.modelVersion is None


def test_get_model_version_signature_versioned():
    step = _versioned_step(modelVersion=1)

    assert step.getModelVersionSignature() == (VersionedAnchor.getModelUri(), 1)


def test_get_model_version_signature_unversioned():
    step = Step(
        model=AddModel,
        inputs={"external.a": "a"},
        outputs={"c": "external.c"},
    )

    assert step.getModelVersionSignature() == (step.model, None)


@pytest.mark.parametrize(
    ("model_version", "tag", "effective"),
    [
        (1, "v1", 1),
        (0, "v0", 0),
        (None, "v2", 2),
    ],
    ids=["pin-v1", "pin-v0", "latest"],
)
def test_model_version_selects_implementation(model_version, tag, effective):
    frame = _versioned_step(modelVersion=model_version).createFrame(i="0")
    state = State(backend={"external.a": 1, "external.b": 2})

    outputs, error = frame.execute(state)

    assert error is None
    assert outputs["external.c"] == 3
    assert outputs["external.tag"] == tag
    assert frame.effectiveModelVersion == effective


def test_model_version_on_unversioned_model_raises():
    frame = _add_step(modelVersion=1).createFrame(i="0")
    state = State(backend={"external.a": 1, "external.b": 2})

    outputs, error = frame.execute(state)

    assert outputs is None
    assert isinstance(error, ValueError)
    assert "modelVersion=1" in str(error)


def test_frame_logs_include_model_version():
    frame = _versioned_step(modelVersion=1).createFrame(i="0")
    state = State(backend={"external.a": 1, "external.b": 2})

    frame.execute(state)

    messages = [r.message for r in frame.executionMetrics.logs]
    assert "modelVersion=1" in messages[0]
    assert "effectiveModelVersion=1" in messages[-1]


def test_execute_passes_execution_context_to_model():
    step = Step(model=ContextModel, inputs={"a": "a"}, outputs={"c": "c"})
    frame = step.createFrame(i="0")

    outputs, error = frame.execute(State(backend={"a": 4}), executionContext=NullExecutionContext())

    assert error is None
    assert outputs == {"c": 4}


def test_locate_raises_when_model_is_not_a_step_model():
    step = Step(
        model="pyswark.lib.pydantic.base.BaseModel",
        inputs={"external.a": "a"},
        outputs={"c": "external.c"},
    )
    frame = step.createFrame(i="0")

    outputs, error = frame.execute(State(backend={"external.a": 1}))

    assert outputs is None
    assert isinstance(error, ValueError)
    assert "must be a StepModel" in str(error)


def test_rename_model_frame_requires_mapping():
    frame = ModelFrame(model=StateRenameModel.getUri(), inputs=["src"], outputs=["dst"])

    with pytest.raises(ValueError, match="renameMapping"):
        frame.execute({"src": 1})


def test_locate_raises_when_model_cannot_be_found():
    step = Step(
        model="missing.module.NoSuchModel",
        inputs={"external.a": "a"},
        outputs={"c": "external.c"},
    )
    frame = step.createFrame(i="0")

    outputs, error = frame.execute(State(backend={"external.a": 1}))

    assert outputs is None
    assert isinstance(error, ValueError)
    assert "could not locate model" in str(error)
