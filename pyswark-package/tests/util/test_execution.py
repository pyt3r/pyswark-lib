import logging
import tracemalloc

from pyswark.util.execution import (
    ExecutionLogRecord,
    ExecutionMetrics,
    ExecutionStatus,
    captureFrameLogs,
    measureExecution,
)
from pyswark.util.log import logger


def test_capture_records_pyswark_logger_lines():
    with captureFrameLogs() as buf:
        logger.info("frame-boundary-test")

    records = buf.records()

    assert len(records) == 1
    assert isinstance(records[0], ExecutionLogRecord)
    assert records[0].level == "INFO"
    assert records[0].logger == "pyswark"
    assert records[0].message == "frame-boundary-test"


def test_capture_is_scoped_to_context():
    with captureFrameLogs() as buf:
        logger.warning("inside")
    logger.warning("outside")

    assert len(buf.records()) == 1
    assert buf.records()[0].message == "inside"


def test_capture_includes_child_pyswark_loggers_and_skips_others():
    child = logging.getLogger("pyswark.child")
    foreign = logging.getLogger("other")

    with captureFrameLogs(loggers=[child, foreign]) as buf:
        child.info("from-child")
        foreign.info("from-foreign")

    messages = [record.message for record in buf.records()]
    assert messages == ["from-child"]


def test_measure_execution_returns_metrics_and_result():
    n = 6 * 1024 * 1024

    def allocate():
        data = bytearray(n)
        return len(data)

    metrics, result, error = measureExecution(allocate)

    assert error is None
    assert result == n
    assert isinstance(metrics, ExecutionMetrics)
    assert metrics.status == ExecutionStatus.SUCCESS
    assert metrics.elapsedSeconds >= 0.0
    assert metrics.peakMemoryGiB > 0.0
    assert metrics.dateCompleted is not None


def test_measure_execution_returns_fail_metrics_and_error():
    def boom():
        raise ValueError("boom")

    metrics, result, error = measureExecution(boom)

    assert isinstance(error, ValueError)
    assert str(error) == "boom"
    assert result is None
    assert metrics.status == ExecutionStatus.FAIL
    assert metrics.elapsedSeconds >= 0.0


def test_measure_execution_attaches_logs_to_metrics():
    def work():
        logger.info("during-work")
        return 7

    metrics, result, error = measureExecution(work)

    assert error is None
    assert result == 7
    assert metrics.status == ExecutionStatus.SUCCESS
    assert len(metrics.logs) == 1
    assert metrics.logs[0].message == "during-work"


def test_measure_execution_calls_before_capture_end_while_logs_are_open():
    seen: list[tuple[str, BaseException | None]] = []

    def work():
        return 1

    def before_end(status, elapsed, peak, error):
        logger.info("summary")
        seen.append((status, error))

    metrics, result, error = measureExecution(work, beforeCaptureEnd=before_end)

    assert error is None
    assert result == 1
    assert seen == [(ExecutionStatus.SUCCESS, None)]
    assert [record.message for record in metrics.logs] == ["summary"]


def test_measure_execution_leaves_existing_tracemalloc_running():
    tracemalloc.start()
    try:
        metrics, result, error = measureExecution(lambda: 3)

        assert error is None
        assert result == 3
        assert metrics.status == ExecutionStatus.SUCCESS
        assert tracemalloc.is_tracing()
    finally:
        tracemalloc.stop()


def test_format_logs_joins_lines_like_console():
    metrics = ExecutionMetrics(
        status=ExecutionStatus.SUCCESS,
        elapsedSeconds=0.01,
        peakMemoryGiB=0.0,
        logs=[
            ExecutionLogRecord(
                timestamp="2026-05-18T00:00:00+00:00",
                level="INFO",
                logger="pyswark",
                message="first",
            ),
            ExecutionLogRecord(
                timestamp="2026-05-18T00:00:01+00:00",
                level="INFO",
                logger="pyswark",
                message="second",
            ),
        ],
    )

    joined = metrics.formatLogs()

    assert joined == (
        "2026-05-18T00:00:00+00:00 :: INFO :: first\n2026-05-18T00:00:01+00:00 :: INFO :: second"
    )
    assert metrics.formatLogs(separator=" | ") == joined.replace("\n", " | ")
