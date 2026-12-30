import json
from datetime import datetime

from pyswark.util.execution import ExecutionStatus, RunStatus
from pyswark.workflow.executable.execution_details import (
    DETAIL_COLUMNS,
    DETAILS_FILENAME,
    ExecutionDetailRow,
    ExecutionDetails,
    aggregate_summary_metrics,
    build_skeleton,
    has_been_invoked_from_details,
    is_complete_from_details,
    is_successful_from_details,
    normalize_step_summary,
    read_details,
    run_status_from_details,
    update_row,
    write_details,
)
from pyswark.workflow.result_view import PreviewResultView


class _FakeStep:
    def __init__(self, model, modelVersion=None):
        self.model = model
        self.modelVersion = modelVersion


class _FakeWorkflow:
    def __init__(self, steps):
        self.steps = steps


def _workflow():
    return _FakeWorkflow(
        [
            _FakeStep("pkg.mod.AddModel", modelVersion=1),
            _FakeStep("pkg.mod.MultiplyModel", modelVersion=2),
        ]
    )


def test_skeleton_one_row_per_step():
    details = build_skeleton(_workflow())

    assert len(details.rows) == 2
    assert details.rows[0].i == 0
    assert details.rows[0].model == "AddModel"
    assert details.rows[1].model == "MultiplyModel"
    assert details.rows[0].status is None


def test_skeleton_keeps_empty_model_label():
    details = build_skeleton(_FakeWorkflow([_FakeStep(None)]))

    assert details.rows[0].model is None


def test_update_row_fills_completed_step():
    details = build_skeleton(_workflow())

    update_row(
        details,
        {
            "i": 0,
            "step": "AddStep",
            "model": "AddModel",
            "modelVersion": 1,
            "effectiveModelVersion": 1,
            "status": ExecutionStatus.SUCCESS,
            "elapsedSeconds": 0.25,
            "peakMemoryGiB": 0.05,
            "logLineCount": 3,
        },
    )

    assert details.rows[0].status == ExecutionStatus.SUCCESS
    assert details.rows[0].elapsedSeconds == 0.25
    assert details.rows[1].status is None


def test_write_and_read_round_trip(tmp_path):
    details = build_skeleton(_workflow())
    update_row(
        details,
        {
            "i": 0,
            "step": "AddStep",
            "model": "AddModel",
            "status": ExecutionStatus.SUCCESS,
            "elapsedSeconds": 0.1,
            "peakMemoryGiB": 0.0,
            "logLineCount": 1,
        },
    )
    path = tmp_path / DETAILS_FILENAME

    write_details(path, details)
    reloaded = read_details(path)

    assert isinstance(reloaded, ExecutionDetails)
    assert reloaded.rows[0].status == ExecutionStatus.SUCCESS
    assert reloaded.rows[1].status is None


def test_read_details_missing_returns_none(tmp_path):
    assert read_details(tmp_path / "missing.pjson") is None


def test_read_details_unreadable_returns_none(tmp_path):
    path = tmp_path / "broken.pjson"
    path.write_text("not-pjson")

    assert read_details(path) is None


def test_read_details_invalid_payload_returns_none(tmp_path):
    path = tmp_path / DETAILS_FILENAME
    path.write_text(json.dumps({"rows": "nope"}))

    assert read_details(path) is None


def test_read_details_wrong_model_returns_none(tmp_path):
    path = tmp_path / DETAILS_FILENAME
    path.write_text(PreviewResultView().toJson())

    assert read_details(path) is None


def test_as_dataframe_columns():
    details = build_skeleton(_workflow())

    df = details.asDataFrame()

    assert list(df.columns) == DETAIL_COLUMNS
    assert len(df) == 2


def test_as_dataframe_empty_rows_keeps_columns():
    df = ExecutionDetails().asDataFrame()

    assert list(df.columns) == DETAIL_COLUMNS
    assert len(df) == 0


def test_completion_and_status_helpers():
    details = build_skeleton(_workflow())
    assert not is_complete_from_details(details)
    assert run_status_from_details(details) == RunStatus.NOT_STARTED

    update_row(
        details,
        {
            "i": 0,
            "status": ExecutionStatus.SUCCESS,
            "elapsedSeconds": 0.1,
            "peakMemoryGiB": 0.0,
            "logLineCount": 1,
        },
    )
    assert not is_complete_from_details(details)
    assert run_status_from_details(details) == RunStatus.RUNNING

    update_row(
        details,
        {
            "i": 1,
            "status": ExecutionStatus.FAIL,
            "elapsedSeconds": 0.2,
            "peakMemoryGiB": 0.0,
            "logLineCount": 2,
        },
    )
    assert is_complete_from_details(details)
    assert not is_successful_from_details(details)
    assert run_status_from_details(details) == RunStatus.FAILED

    details2 = build_skeleton(_workflow())
    update_row(
        details2,
        {
            "i": 0,
            "status": ExecutionStatus.SUCCESS,
            "elapsedSeconds": 0.1,
            "peakMemoryGiB": 0.0,
            "logLineCount": 1,
        },
    )
    update_row(
        details2,
        {
            "i": 1,
            "status": ExecutionStatus.CACHE_HIT,
            "elapsedSeconds": 0.0,
            "peakMemoryGiB": 0.0,
            "logLineCount": 0,
        },
    )
    assert details2.rows[1].status == ExecutionStatus.SUCCESS
    assert details2.rows[1].cacheHit
    assert is_successful_from_details(details2)
    assert run_status_from_details(details2) == RunStatus.SUCCESS


def test_normalize_step_summary_maps_cache_hit():
    out = normalize_step_summary({"status": ExecutionStatus.CACHE_HIT})

    assert out["status"] == ExecutionStatus.SUCCESS
    assert out["cacheHit"]


def test_has_been_invoked_from_details():
    skeleton = build_skeleton(_workflow())
    assert not has_been_invoked_from_details(skeleton)
    assert not has_been_invoked_from_details(None)

    update_row(
        skeleton,
        {
            "i": 0,
            "status": ExecutionStatus.SUCCESS,
            "elapsedSeconds": 0.1,
            "peakMemoryGiB": 0.0,
            "logLineCount": 1,
        },
    )
    assert has_been_invoked_from_details(skeleton)


def test_run_status_from_details_none_is_not_started():
    assert run_status_from_details(None) == RunStatus.NOT_STARTED


def test_aggregate_summary_metrics_cache_counts():
    details = ExecutionDetails(
        rows=[
            ExecutionDetailRow(
                i=0,
                status=ExecutionStatus.SUCCESS,
                cacheHit=False,
                elapsedSeconds=0.5,
                peakMemoryGiB=0.2,
            ),
            ExecutionDetailRow(
                i=1,
                status=ExecutionStatus.SUCCESS,
                cacheHit=True,
                elapsedSeconds=0.0,
                peakMemoryGiB=0.4,
            ),
        ]
    )

    metrics = aggregate_summary_metrics(details)

    assert metrics["status"] == RunStatus.SUCCESS
    assert metrics["invoked"]
    assert metrics["cacheHitCount"] == 1
    assert metrics["executedCount"] == 1


def test_update_row_persists_date_completed():
    details = build_skeleton(_workflow())
    stamp = "2026-06-05T12:00:00+00:00"

    update_row(
        details,
        {
            "i": 0,
            "status": ExecutionStatus.SUCCESS,
            "elapsedSeconds": 0.1,
            "peakMemoryGiB": 0.0,
            "logLineCount": 1,
            "dateCompleted": stamp,
        },
    )

    assert details.rows[0].dateCompleted == stamp


def test_aggregate_summary_metrics_max_date_completed():
    earlier = "2026-06-05T10:00:00+00:00"
    later = "2026-06-05T12:00:00+00:00"
    details = ExecutionDetails(
        rows=[
            ExecutionDetailRow(
                i=0,
                status=ExecutionStatus.SUCCESS,
                cacheHit=False,
                elapsedSeconds=0.5,
                peakMemoryGiB=0.2,
                dateCompleted=earlier,
            ),
            ExecutionDetailRow(
                i=1,
                status=ExecutionStatus.SUCCESS,
                cacheHit=True,
                elapsedSeconds=0.0,
                peakMemoryGiB=0.4,
                dateCompleted=later,
            ),
        ]
    )

    metrics = aggregate_summary_metrics(details)

    assert metrics["date_completed"] == datetime.fromisoformat(later)


def test_aggregate_summary_metrics_ignores_invalid_dates():
    details = ExecutionDetails(
        rows=[
            ExecutionDetailRow(
                i=0,
                status=ExecutionStatus.SUCCESS,
                cacheHit=False,
                elapsedSeconds=0.5,
                peakMemoryGiB=0.2,
                dateCompleted="not-a-date",
            ),
        ]
    )

    metrics = aggregate_summary_metrics(details)

    assert metrics["date_completed"] is None


def test_aggregate_summary_metrics_date_completed_none_when_unrun():
    metrics = aggregate_summary_metrics(build_skeleton(_workflow()))

    assert metrics["date_completed"] is None


def test_aggregate_summary_metrics_none_details():
    metrics = aggregate_summary_metrics(None)

    assert metrics["status"] == RunStatus.NOT_STARTED
    assert not metrics["invoked"]
