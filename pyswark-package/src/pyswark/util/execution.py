"""
Execution measurement helpers.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import logging
from time import perf_counter
import tracemalloc
from typing import Callable, Iterator, ParamSpec, TypeVar

from pydantic import Field, field_validator

from pyswark.lib.pydantic import base

from pyswark.util.log import logger as pyswark_logger


P = ParamSpec( "P" )
T = TypeVar( "T" )
BYTES_PER_GIB = 1024**3

class ExecutionStatus:
    """Per-step frame execution status (metrics on :class:`StepFrame`)."""

    SUCCESS   = "SUCCESS"
    FAIL      = "FAIL"
    CACHE_HIT = "CACHE_HIT"


class RunStatus:
    """Aggregate run status for a workflow executable (registry / details summary)."""

    NOT_STARTED = "not_started"
    RUNNING     = "running"
    SUCCESS     = "success"
    FAILED      = "failed"


class ExecutionLogRecord( base.BaseModel ):
    """One log line captured during a frame execution boundary."""

    timestamp : str
    level     : str
    logger    : str
    message   : str


class ExecutionMetrics( base.BaseModel ):
    """Timing, status, peak-memory, and captured log lines for one function call."""

    status           : str
    elapsedSeconds   : float
    peakMemoryGiB    : float
    logs             : list[ ExecutionLogRecord ] = Field( default_factory=list )
    dateCompleted    : str | None = None

    @field_validator( "elapsedSeconds", "peakMemoryGiB" )
    @classmethod
    def roundToThreeDecimals( cls, v: float ) -> float:
        return round( v, 3 )

    def formatLogs( self, separator: str = "\n" ) -> str:
        """
        Concatenate captured log lines for display.

        Each line uses the same ``timestamp :: LEVEL :: message`` shape as
        :mod:`pyswark.util.log` console output.
        """
        return separator.join(
            f"{record.timestamp} :: {record.level} :: {record.message}"
            for record in self.logs
        )


class _FrameLogBuffer:
    def __init__( self ):
        self._records : list[ ExecutionLogRecord ] = []

    def append( self, record: logging.LogRecord ):
        timestamp = datetime.fromtimestamp(
            record.created,
            tz=timezone.utc,
        ).isoformat()
        self._records.append(
            ExecutionLogRecord(
                timestamp=timestamp,
                level=record.levelname,
                logger=record.name,
                message=record.getMessage(),
            ))

    def records( self ) -> list[ ExecutionLogRecord ]:
        return list( self._records )


class _PyswarkLoggerFilter( logging.Filter ):
    def filter( self, record: logging.LogRecord ) -> bool:
        name = record.name
        return name == "pyswark" or name.startswith( "pyswark." )


class _FrameLogHandler( logging.Handler ):
    def __init__( self, buffer: _FrameLogBuffer ):
        super().__init__( level=logging.DEBUG )
        self._buffer = buffer
        self.addFilter( _PyswarkLoggerFilter( ))

    def emit( self, record: logging.LogRecord ):
        self._buffer.append( record )


@contextmanager
def captureFrameLogs( loggers: list[ logging.Logger ] | None = None ) -> Iterator[ _FrameLogBuffer ]:
    """
    Attach a capture handler to workflow loggers for the duration of the context.

    Does not replace the global ``pyswark`` ``StreamHandler``; capture is additive.
    ``loggers`` defaults to :data:`pyswark.util.log.logger`.
    """
    buffer  = _FrameLogBuffer()
    handler = _FrameLogHandler( buffer )
    targets = loggers if loggers is not None else [ pyswark_logger ]

    for log in targets:
        log.addHandler( handler )
    try:
        yield buffer
    finally:
        for log in targets:
            log.removeHandler( handler )


def measureExecution(
    func: Callable[ P, T ],
    *args: P.args,
    beforeCaptureEnd: Callable[ [ str, float, float, BaseException | None ],
        None,
    ] | None = None,
    **kwargs: P.kwargs,
) -> tuple[ ExecutionMetrics, T | None, BaseException | None ]:
    """
    Execute ``func`` and return ``(metrics, result, error)``.

    On success, ``error`` is ``None`` and ``metrics.status`` is
    :attr:`ExecutionStatus.SUCCESS`. On failure, ``result`` is ``None``,
    ``error`` is the caught exception, and status is :attr:`ExecutionStatus.FAIL`.
    ``metrics.logs`` contains lines emitted on the configured frame loggers during
    the call (including I/O ``Log.decorate`` messages on ``pyswark``).

    If ``beforeCaptureEnd`` is set, it is called with
    ``(status, elapsedSeconds, peakMemoryGiB, error)`` after ``func`` finishes
    but while log capture is still active (for frame summary / failure lines on
    ``pyswark``).
    """
    startedTracing = tracemalloc.is_tracing()
    if not startedTracing:
        tracemalloc.start()

    baselineCurrent, _ = tracemalloc.get_traced_memory()
    tracemalloc.reset_peak()
    startedAt = perf_counter()
    status    = ExecutionStatus.FAIL
    result    = None
    error     = None

    with captureFrameLogs() as log_buf:
        try:
            result = func( *args, **kwargs )
            status = ExecutionStatus.SUCCESS
        except Exception as exc:
            error = exc
        finally:
            elapsedSeconds = perf_counter() - startedAt
            _, peakMemory  = tracemalloc.get_traced_memory()
            peakMemoryGiB  = max( 0, peakMemory - baselineCurrent ) / BYTES_PER_GIB
            if not startedTracing:
                tracemalloc.stop()
        if beforeCaptureEnd is not None:
            beforeCaptureEnd( status, elapsedSeconds, peakMemoryGiB, error )

    metrics = ExecutionMetrics(
        status         = status,
        elapsedSeconds = elapsedSeconds,
        peakMemoryGiB  = peakMemoryGiB,
        logs           = log_buf.records(),
        dateCompleted  = datetime.now( timezone.utc ).isoformat(),
    )

    return metrics, result, error
