from concurrent.futures import ThreadPoolExecutor

import pandas
import pytest
from pandas.testing import assert_frame_equal
from pyswark.gluedb.container.base import BaseContainer
from pyswark.util.execution import ExecutionLogRecord, ExecutionMetrics, ExecutionStatus
from pyswark.workflow.executable.executable import Executable
from pyswark.workflow.executable.execution_details import (
    DETAILS_FILENAME,
    ExecutionDetailRow,
    ExecutionDetails,
    write_details,
)
from pyswark.workflow.step import Step
from pyswark.workflow.workflow import Workflow

from workflow.executable.helpers import AddModel, buildExecutableContainer


@pytest.fixture
def executable(tmp_path):
    path = buildExecutableContainer(tmp_path)
    return Executable(path=path)


def _add_workflow():
    return Workflow(
        steps=[
            Step(
                model=AddModel,
                inputs={"a": "a", "b": "b"},
                outputs={"c": "d"},
            )
        ]
    )


def test_get_last_attempted_none_before_frame_files_exist(executable):
    fc = executable.getFramesContainer()

    assert fc.getLastAttempted() is None


def test_get_attempted_names_empty_before_frame_files(executable):
    fc = executable.getFramesContainer()

    assert fc.getAttemptedNames() == []


def test_is_complete_false_before_execution(executable):
    assert not executable.getFramesContainer().isComplete()
    assert not executable.getFramesContainer().isSuccessful()


def test_after_execute_completion_helpers(executable):
    executable.run()
    fc = executable.getFramesContainer()

    assert fc.isComplete()
    assert fc.getAttemptedNames() == ["0"]
    last = fc.getLastAttempted()
    assert last is not None
    assert last.i == "0"


def test_extract_normalizes_index_types(executable):
    executable.run()
    fc = executable.getFramesContainer()
    frame = fc.extract("0")

    assert fc.extract(0).i == frame.i
    assert fc.extract(0.0).i == frame.i


def test_get_execution_summary_uses_container_thread_pool_by_default(executable):
    executable.run()
    fc = executable.getFramesContainer()

    df = fc.getExecutionSummary()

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
    assert df.iloc[0]["i"] == "0"
    assert df.iloc[0]["model"] == "AddModel"
    assert df.iloc[0]["modelVersion"] is None
    assert df.iloc[0]["effectiveModelVersion"] is None
    assert df.iloc[0]["status"] == ExecutionStatus.SUCCESS


def test_get_execution_summary_explicit_executor_matches_omitted(executable):
    executable.run()
    fc = executable.getFramesContainer()
    df_default = fc.getExecutionSummary()

    with ThreadPoolExecutor(max_workers=2) as injected:
        df_injected = fc.getExecutionSummary(injected)

    assert_frame_equal(df_default, df_injected)


def test_get_thread_pool_executor_uses_base_max_workers(executable):
    fc = executable.getFramesContainer()

    with fc.getThreadPoolExecutor() as executor:
        assert isinstance(executor, ThreadPoolExecutor)
        assert executor._max_workers == BaseContainer.MAX_WORKERS


def test_after_execute_is_successful_and_succeeded_names(executable):
    executable.run()
    fc = executable.getFramesContainer()

    assert fc.getAttemptedNames() == ["0"]
    assert fc.getSucceededNames() == ["0"]
    assert fc.isSuccessful()


def test_frame_metrics_logs_round_trip(executable):
    fc = executable.getFramesContainer()
    frame = _add_workflow().createFrame(0)
    frame.executionMetrics = ExecutionMetrics(
        status=ExecutionStatus.SUCCESS,
        elapsedSeconds=0.01,
        peakMemoryGiB=0.0,
        logs=[
            ExecutionLogRecord(
                timestamp="2026-05-18T00:00:00+00:00",
                level="INFO",
                logger="pyswark",
                message="persisted-line",
            )
        ],
    )

    fc.postFrame(frame)
    loaded = fc.extract("0")

    assert len(loaded.executionMetrics.logs) == 1
    assert loaded.executionMetrics.logs[0].message == "persisted-line"


def test_get_execution_summary_empty_before_frames_exist(executable):
    df = executable.getFramesContainer().getExecutionSummary()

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
    assert len(df) == 0


def test_get_execution_summary_tolerates_missing_metrics(executable):
    fc = executable.getFramesContainer()
    frame = _add_workflow().createFrame(0)
    fc.postFrame(frame)

    df = fc.getExecutionSummary()

    assert len(df) == 1
    assert df.iloc[0]["status"] is None
    assert df.iloc[0]["logLineCount"] == 0
    assert df.iloc[0]["dateCompleted"] is None


def test_post_unknown_frame_raises(executable):
    fc = executable.getFramesContainer()
    frame = _add_workflow().createFrame(0)
    frame.i = "9"

    with pytest.raises(ValueError, match="write handler not specified"):
        fc.postFrame(frame)


def test_fail_frame_is_attempted_not_succeeded(executable):
    fc = executable.getFramesContainer()
    frame = _add_workflow().createFrame(0)
    frame.executionMetrics = ExecutionMetrics(
        status=ExecutionStatus.FAIL,
        elapsedSeconds=0.01,
        peakMemoryGiB=0.0,
    )
    fc.postFrame(frame)
    write_details(
        fc.path.parent / DETAILS_FILENAME,
        ExecutionDetails(
            rows=[
                ExecutionDetailRow(
                    i=0,
                    status=ExecutionStatus.FAIL,
                    elapsedSeconds=0.01,
                    peakMemoryGiB=0.0,
                ),
            ]
        ),
    )

    assert fc.getAttemptedNames() == ["0"]
    assert fc.getSucceededNames() == []
    assert fc.isComplete()
    assert not fc.isSuccessful()
    assert fc.getLastAttempted().executionMetrics.status == ExecutionStatus.FAIL
