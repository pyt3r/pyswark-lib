"""
Persisted per-run execution details for a workflow Executable.

A ``.details.pjson`` artifact is written next to ``workflow.pjson`` at the
container root. It contains one :class:`ExecutionDetailRow` per workflow step
(by index) and is updated as frames complete; on failure mid-run, the failing
step row carries the FAIL status and later rows remain blank. The artifact is
always persisted (success or failure) by :meth:`Executable.execute`.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas

from pyswark.core.io import api
from pyswark.lib.pydantic import base
from pyswark.util.execution import ExecutionStatus, RunStatus


DETAILS_FILENAME = ".details.pjson"
"""Hidden so the GlueDb container validation ignores the file at the workflow root."""

DETAIL_COLUMNS = [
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


class ExecutionDetailRow( base.BaseModel ):
    """One per-step row in a workflow execution details artifact."""

    i                     : int
    step                  : str | None = None
    model                 : str | None = None
    modelVersion          : int | None = None
    effectiveModelVersion : int | None = None
    status                : str | None = None
    cacheHit              : bool | None = None
    elapsedSeconds        : float | None = None
    peakMemoryGiB         : float | None = None
    logLineCount          : int = 0
    dateCompleted         : str | None = None


class ExecutionDetails( base.BaseModel ):
    """Per-step execution details persisted as ``details.pjson`` at the container root."""

    rows : list[ ExecutionDetailRow ] = []

    def asDataFrame( self ) -> pandas.DataFrame:
        if not self.rows:
            return pandas.DataFrame( columns=DETAIL_COLUMNS )
        df = pandas.DataFrame([ row.model_dump( exclude_none=False ) for row in self.rows ])
        return df[ DETAIL_COLUMNS ]


def _model_label( dotted: str | None ) -> str | None:
    """Last segment of a dotted import path, matching :meth:`StepFrame._getModelName`."""
    if not dotted:
        return dotted
    return dotted.rsplit( ".", 1 )[ -1 ]


def normalize_step_summary( summary: dict ) -> dict:
    """
    Map frame summaries into persisted detail shape.

    Cache hits keep ``status=SUCCESS`` with ``cacheHit=True`` (frame metrics may
    still use :data:`~pyswark.util.execution.ExecutionStatus.CACHE_HIT`).
    """
    out = dict( summary )
    status = out.get( "status" )
    if status == ExecutionStatus.CACHE_HIT:
        out[ "status" ]   = ExecutionStatus.SUCCESS
        out[ "cacheHit" ] = True
    elif status == ExecutionStatus.SUCCESS:
        out.setdefault( "cacheHit", False )
    elif status == ExecutionStatus.FAIL:
        out.setdefault( "cacheHit", False )
    return out


def build_skeleton( workflow ) -> ExecutionDetails:
    """One blank :class:`ExecutionDetailRow` per workflow step index."""
    rows = [
        ExecutionDetailRow(
            i                     = idx,
            step                  = type( step ).__name__,
            model                 = _model_label( step.model ),
            modelVersion          = step.modelVersion,
            effectiveModelVersion = None,
            cacheHit              = None,
        )
        for idx, step in enumerate( workflow.steps )
    ]
    return ExecutionDetails( rows=rows )


def update_row( details: ExecutionDetails, summary: dict ) -> None:
    """Merge a :meth:`StepFrame.getExecutionSummary` payload into the matching row."""
    summary = normalize_step_summary( summary )
    i       = int( summary[ "i" ])
    for row in details.rows:
        if row.i == i:
            for key, value in summary.items():
                if key == "i":
                    continue
                if hasattr( row, key ):
                    setattr( row, key, value )
            return


def write_details( path: str | Path, details: ExecutionDetails ) -> None:
    """Persist *details* as a pjson artifact at *path* (overwrites any prior file)."""
    api.write( details, str( path ), datahandler="pjson", overwrite=True )


def read_details( path: str | Path ) -> ExecutionDetails | None:
    """Load :class:`ExecutionDetails` from *path*; returns ``None`` when missing or unreadable."""
    p = Path( path )
    if not p.exists():
        return None
    try:
        loaded = api.read( str( p ), datahandler="pjson" )
    except Exception:
        return None
    if isinstance( loaded, ExecutionDetails ):
        return loaded
    if isinstance( loaded, dict ):
        try:
            return ExecutionDetails( **loaded )
        except Exception:
            return None
    return None


def has_been_invoked_from_details( details: ExecutionDetails | None ) -> bool:
    """True when at least one step row has a non-null ``status`` (run was started)."""
    if details is None or not details.rows:
        return False
    return any( row.status is not None for row in details.rows )


def is_complete_from_details( details: ExecutionDetails ) -> bool:
    """Every step row has a non-null ``status``."""
    return bool( details.rows ) and all( row.status is not None for row in details.rows )


def is_successful_from_details( details: ExecutionDetails ) -> bool:
    """Complete run where every attempted step has ``status=SUCCESS``."""
    if not is_complete_from_details( details ):
        return False
    return all( row.status == ExecutionStatus.SUCCESS for row in details.rows )


def _parse_date_completed( value: str ) -> datetime | None:
    """Parse a persisted ``dateCompleted`` ISO string for comparison."""
    try:
        text = value.replace( "Z", "+00:00" ) if value.endswith( "Z" ) else value
        return datetime.fromisoformat( text )
    except ( TypeError, ValueError ):
        return None


def run_status_from_details( details: ExecutionDetails | None ) -> str:
    """Aggregate :class:`RunStatus` from persisted details."""
    if details is None or not details.rows:
        return RunStatus.NOT_STARTED
    attempted = [ row for row in details.rows if row.status is not None ]
    if not attempted:
        return RunStatus.NOT_STARTED
    if any( row.status == ExecutionStatus.FAIL for row in attempted ):
        return RunStatus.FAILED
    if is_successful_from_details( details ):
        return RunStatus.SUCCESS
    return RunStatus.RUNNING


def aggregate_summary_metrics( details: ExecutionDetails | None ) -> dict:
    """
    Registry summary fields derived from persisted details.

    Returns ``stepCount``, ``elapsedSeconds``, ``peakMemoryGiB``, ``status``
    (:class:`RunStatus`), ``cacheHitCount``, and ``executedCount`` (steps that
    ran without cache).
    """
    result = {
        "invoked"          : False,
        "stepCount"      : 0,
        "elapsedSeconds" : 0.0,
        "peakMemoryGiB"  : None,
        "status"         : RunStatus.NOT_STARTED,
        "cacheHitCount"  : 0,
        "executedCount"  : 0,
        "date_completed" : None,
    }
    if details is None or not details.rows:
        return result

    result[ "invoked" ]     = has_been_invoked_from_details( details )
    result[ "status" ]    = run_status_from_details( details )
    result[ "stepCount" ] = len( details.rows )

    elapsed = [ row.elapsedSeconds for row in details.rows if row.elapsedSeconds is not None ]
    if elapsed:
        result[ "elapsedSeconds" ] = float( sum( elapsed ))

    peaks = [ row.peakMemoryGiB for row in details.rows if row.peakMemoryGiB is not None ]
    if peaks:
        result[ "peakMemoryGiB" ] = float( max( peaks ))

    attempted = [ row for row in details.rows if row.status is not None ]
    result[ "cacheHitCount" ] = sum( 1 for row in attempted if row.cacheHit is True )
    result[ "executedCount" ] = sum(
        1 for row in attempted
        if row.status == ExecutionStatus.SUCCESS and row.cacheHit is False
    )

    completed = [
        _parse_date_completed( row.dateCompleted )
        for row in details.rows
        if row.dateCompleted
    ]
    completed = [ dt for dt in completed if dt is not None ]
    if completed:
        result[ "date_completed" ] = max( completed )

    return result
