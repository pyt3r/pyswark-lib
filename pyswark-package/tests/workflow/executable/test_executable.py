from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pandas
import pytest
from pyswark.gluedb.container.base import BaseContainer
from pyswark.util.execution import ExecutionStatus
from pyswark.workflow.executable.executable import Executable
from pyswark.workflow.executable.execution_details import DETAILS_FILENAME, read_details
from pyswark.workflow.execution_context import NullExecutionContext
from pyswark.workflow.state import State, StateFromContainer
from pyswark.workflow.step import Step
from pyswark.workflow.test_support import RaisingStepModel

from workflow.executable.helpers import (
    buildExecutableContainer,
    buildFailingExecutableContainer,
)


@pytest.fixture
def executable(tmp_path):
    path = buildExecutableContainer(tmp_path)
    return Executable(path=path)


def test_run_stores_execution_context(executable):
    ctx = NullExecutionContext()

    executable.run(executionContext=ctx)

    assert executable.executionContext is ctx


def test_run_writes_outputs_and_frames(executable):
    result = executable.run()

    assert result is executable
    assert executable.getStateContainer().outputs.extract("d").d == 2235
    assert executable.getFramesContainer().extract("0").i == "0"


def test_step_frame_execute_captures_model_log_before_failure():
    step = Step(
        model=RaisingStepModel,
        inputs={"a": "a", "b": "b"},
        outputs={"c": "d"},
    )
    frame = step.createFrame(0)
    state = State(backend={"a": {"v": 1}, "b": {"v": 2}})

    outputs, error = frame.execute(state)

    assert outputs is None
    assert isinstance(error, ValueError)
    messages = [r.message for r in frame.executionMetrics.logs]
    assert "raising" in messages
    assert "Frame execution failed: ValueError: boom" in messages
    assert messages[-1].startswith("Frame executed with status=FAIL")


def test_run_persists_frame_logs_list_on_success(executable):
    executable.run()

    frame = executable.getFramesContainer().extract("0")

    assert isinstance(frame.executionMetrics.logs, list)


def test_run_writes_execution_details_on_success(executable):
    executable.run()

    details = read_details(executable.path / DETAILS_FILENAME)

    assert details is not None
    assert len(details.rows) == 1
    assert details.rows[0].status == ExecutionStatus.SUCCESS
    assert not details.rows[0].cacheHit
    assert details.rows[0].model == "AddModel"


def test_run_writes_execution_details_on_failure(tmp_path):
    path = buildFailingExecutableContainer(tmp_path)
    exe = Executable(path=path)

    with pytest.raises(ValueError, match="boom"):
        exe.run()

    details = read_details(path / DETAILS_FILENAME)
    assert details is not None
    assert len(details.rows) == 1
    assert details.rows[0].status == ExecutionStatus.FAIL


def test_run_persists_fail_frame_before_reraise(tmp_path):
    path = buildFailingExecutableContainer(tmp_path)
    exe = Executable(path=path)

    with pytest.raises(ValueError, match="boom"):
        exe.run()

    fc = exe.getFramesContainer()
    frame = fc.extract("0")
    messages = [r.message for r in frame.executionMetrics.logs]
    assert fc.getAttemptedNames() == ["0"]
    assert frame.executionMetrics.status == ExecutionStatus.FAIL
    assert "raising" in messages
    assert "Frame execution failed: ValueError: boom" in messages
    assert messages.index("Frame execution failed: ValueError: boom") == len(messages) - 2
    assert messages[-1].startswith("Frame executed with status=FAIL")
    assert not fc.isSuccessful()


def test_run_raises_when_persist_fails(executable):
    with patch.object(
        type(executable.getStateContainer()),
        "post",
        side_effect=RuntimeError("persist failed"),
    ):
        with pytest.raises(RuntimeError, match="persist failed"):
            executable.run()


def test_get_state_reduced_filters_to_required_workflow_inputs(executable):
    reduced = executable.getWorkflow().reduceState(State({"a": 1, "b": 2, "d": 3}))

    assert reduced.backend == {"a": 1, "b": 2}


def test_extract_state_with_names_loads_subset(executable):
    state = executable.extractState(names=["a", "b"])

    assert set(state.backend) == {"a", "b"}
    assert state.backend["a"]["v"] == 1825
    assert state.backend["b"]["v"] == 410


def test_extract_state_all_slots_after_run(executable):
    executable.run()

    state = executable.extractState()

    assert set(state.backend) == {"a", "b", "d"}
    assert state.backend["d"].d == 2235


def test_acquire_state_lazy_extract(executable):
    executable.run()

    state = executable.acquireState()

    assert isinstance(state, StateFromContainer)
    assert state.getNames() == ["a", "b", "d"]
    assert state.extract("d").d == 2235


def test_acquire_state_with_names(executable):
    executable.run()

    state = executable.acquireState(names=["d"])

    assert state.getNames() == ["d"]
    assert state.extract("d").d == 2235


def test_extract_frame_and_state_after_run(executable):
    executable.run()

    frame, state = executable.extractFrameAndState(0)

    assert frame.i == "0"
    assert set(state.backend) == {"a", "b", "d"}
    assert state.backend["d"].d == 2235


def test_get_summary_dataframe_after_run(executable):
    executable.run()

    df = executable.getDetails()
    row = df.iloc[0]

    assert isinstance(df, pandas.DataFrame)
    assert len(df) == 1
    assert list(df.columns) == [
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
    ]
    assert row["i"] == "0"
    assert row["step"] == "Step"
    assert row["model"] == "AddModel"
    assert row["modelVersion"] is None
    assert row["effectiveModelVersion"] is None
    assert row["status"] == ExecutionStatus.SUCCESS
    assert row["elapsedSeconds"] >= 0.0
    assert row["peakMemoryGiB"] >= 0.0
    assert isinstance(row["dateCompleted"], str)
    assert row["dateCompleted"]


def test_get_details_accepts_injected_executor(executable):
    executable.run()

    with ThreadPoolExecutor(max_workers=2) as executor:
        df = executable.getDetails(executor=executor)

    assert len(df) == 1


def test_workflow_container_thread_pool_matches_base(executable):
    wc = executable.workflowContainer

    with wc.getThreadPoolExecutor() as executor:
        assert isinstance(executor, ThreadPoolExecutor)
        assert executor._max_workers == BaseContainer.MAX_WORKERS


def test_executable_run_uses_base_container_thread_pool_factory(executable):
    with patch.object(
        BaseContainer,
        "getThreadPoolExecutor",
        wraps=BaseContainer.getThreadPoolExecutor,
    ) as spy:
        executable.run()

    spy.assert_called()


def test_tear_down_removes_container_dir(executable):
    assert executable.path.exists()

    executable.tearDown()

    assert not executable.path.exists()


def test_tree_prints_container_layout(executable, capsys):
    executable.tree()

    captured = capsys.readouterr()
    assert "workflow.pjson" in captured.out or "state.gluedbc" in captured.out
