"""Unit tests for the persisted workflow execution-details artifact."""

import shutil
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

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


class _FakeStep:
    def __init__( self, model, modelVersion=None ):
        self.model        = model
        self.modelVersion = modelVersion


class _FakeWorkflow:
    def __init__( self, steps ):
        self.steps = steps


class ExecutionDetailsTestCases( unittest.TestCase ):

    def setUp( self ):
        self.tempdir = tempfile.mkdtemp()

    def tearDown( self ):
        shutil.rmtree( self.tempdir )

    def _workflow( self ):
        return _FakeWorkflow([
            _FakeStep( "pkg.mod.AddModel", modelVersion=1 ),
            _FakeStep( "pkg.mod.MultiplyModel", modelVersion=2 ),
        ])

    def test_skeleton_one_row_per_step( self ):
        details = build_skeleton( self._workflow( ))
        self.assertEqual( len( details.rows ), 2 )
        self.assertEqual( details.rows[ 0 ].i, 0 )
        self.assertEqual( details.rows[ 0 ].model, "AddModel" )
        self.assertEqual( details.rows[ 1 ].model, "MultiplyModel" )
        self.assertIsNone( details.rows[ 0 ].status )

    def test_update_row_fills_completed_step( self ):
        details = build_skeleton( self._workflow( ))
        update_row( details, {
            "i"                     : 0,
            "step"                  : "AddStep",
            "model"                 : "AddModel",
            "modelVersion"          : 1,
            "effectiveModelVersion" : 1,
            "status"                : ExecutionStatus.SUCCESS,
            "elapsedSeconds"        : 0.25,
            "peakMemoryGiB"         : 0.05,
            "logLineCount"          : 3,
        })
        self.assertEqual( details.rows[ 0 ].status, ExecutionStatus.SUCCESS )
        self.assertEqual( details.rows[ 0 ].elapsedSeconds, 0.25 )
        self.assertIsNone( details.rows[ 1 ].status )

    def test_write_and_read_round_trip( self ):
        details = build_skeleton( self._workflow( ))
        update_row( details, {
            "i"              : 0,
            "step"           : "AddStep",
            "model"          : "AddModel",
            "status"         : ExecutionStatus.SUCCESS,
            "elapsedSeconds" : 0.1,
            "peakMemoryGiB"  : 0.0,
            "logLineCount"   : 1,
        })
        path = Path( self.tempdir ) / DETAILS_FILENAME
        write_details( path, details )
        reloaded = read_details( path )

        self.assertIsInstance( reloaded, ExecutionDetails )
        self.assertEqual( reloaded.rows[ 0 ].status, ExecutionStatus.SUCCESS )
        self.assertIsNone( reloaded.rows[ 1 ].status )

    def test_read_details_missing_returns_none( self ):
        self.assertIsNone( read_details( Path( self.tempdir ) / "missing.pjson" ))

    def test_as_dataframe_columns( self ):
        details = build_skeleton( self._workflow( ))
        df      = details.asDataFrame()
        self.assertEqual( list( df.columns ), DETAIL_COLUMNS )
        self.assertEqual( len( df ), 2 )

    def test_completion_and_status_helpers( self ):
        details = build_skeleton( self._workflow( ))
        self.assertFalse( is_complete_from_details( details ))
        self.assertEqual( run_status_from_details( details ), RunStatus.NOT_STARTED )

        update_row( details, { "i": 0, "status": ExecutionStatus.SUCCESS, "elapsedSeconds": 0.1, "peakMemoryGiB": 0.0, "logLineCount": 1 })
        self.assertFalse( is_complete_from_details( details ))
        self.assertEqual( run_status_from_details( details ), RunStatus.RUNNING )

        update_row( details, { "i": 1, "status": ExecutionStatus.FAIL, "elapsedSeconds": 0.2, "peakMemoryGiB": 0.0, "logLineCount": 2 })
        self.assertTrue( is_complete_from_details( details ))
        self.assertFalse( is_successful_from_details( details ))
        self.assertEqual( run_status_from_details( details ), RunStatus.FAILED )

        details2 = build_skeleton( self._workflow( ))
        update_row( details2, { "i": 0, "status": ExecutionStatus.SUCCESS, "elapsedSeconds": 0.1, "peakMemoryGiB": 0.0, "logLineCount": 1 })
        update_row( details2, { "i": 1, "status": ExecutionStatus.CACHE_HIT, "elapsedSeconds": 0.0, "peakMemoryGiB": 0.0, "logLineCount": 0 })
        self.assertEqual( details2.rows[ 1 ].status, ExecutionStatus.SUCCESS )
        self.assertTrue( details2.rows[ 1 ].cacheHit )
        self.assertTrue( is_successful_from_details( details2 ))
        self.assertEqual( run_status_from_details( details2 ), RunStatus.SUCCESS )

    def test_normalize_step_summary_maps_cache_hit( self ):
        out = normalize_step_summary({ "status": ExecutionStatus.CACHE_HIT })
        self.assertEqual( out[ "status" ], ExecutionStatus.SUCCESS )
        self.assertTrue( out[ "cacheHit" ])

    def test_has_been_invoked_from_details( self ):
        skeleton = build_skeleton( self._workflow( ))
        self.assertFalse( has_been_invoked_from_details( skeleton ))
        update_row( skeleton, { "i": 0, "status": ExecutionStatus.SUCCESS, "elapsedSeconds": 0.1, "peakMemoryGiB": 0.0, "logLineCount": 1 })
        self.assertTrue( has_been_invoked_from_details( skeleton ))

    def test_aggregate_summary_metrics_cache_counts( self ):
        details = ExecutionDetails( rows=[
            ExecutionDetailRow( i=0, status=ExecutionStatus.SUCCESS, cacheHit=False, elapsedSeconds=0.5, peakMemoryGiB=0.2 ),
            ExecutionDetailRow( i=1, status=ExecutionStatus.SUCCESS, cacheHit=True, elapsedSeconds=0.0, peakMemoryGiB=0.4 ),
        ])
        metrics = aggregate_summary_metrics( details )
        self.assertEqual( metrics[ "status" ], RunStatus.SUCCESS )
        self.assertTrue( metrics[ "invoked" ])
        self.assertEqual( metrics[ "cacheHitCount" ], 1 )
        self.assertEqual( metrics[ "executedCount" ], 1 )

    def test_update_row_persists_date_completed( self ):
        details = build_skeleton( self._workflow( ))
        stamp = "2026-06-05T12:00:00+00:00"
        update_row( details, {
            "i"             : 0,
            "status"        : ExecutionStatus.SUCCESS,
            "elapsedSeconds": 0.1,
            "peakMemoryGiB" : 0.0,
            "logLineCount"  : 1,
            "dateCompleted" : stamp,
        })
        self.assertEqual( details.rows[ 0 ].dateCompleted, stamp )

    def test_aggregate_summary_metrics_max_date_completed( self ):
        earlier = "2026-06-05T10:00:00+00:00"
        later   = "2026-06-05T12:00:00+00:00"
        details = ExecutionDetails( rows=[
            ExecutionDetailRow(
                i=0, status=ExecutionStatus.SUCCESS, cacheHit=False,
                elapsedSeconds=0.5, peakMemoryGiB=0.2, dateCompleted=earlier,
            ),
            ExecutionDetailRow(
                i=1, status=ExecutionStatus.SUCCESS, cacheHit=True,
                elapsedSeconds=0.0, peakMemoryGiB=0.4, dateCompleted=later,
            ),
        ])
        metrics = aggregate_summary_metrics( details )
        self.assertEqual(
            metrics[ "date_completed" ],
            datetime.fromisoformat( later ),
        )

    def test_aggregate_summary_metrics_date_completed_none_when_unrun( self ):
        metrics = aggregate_summary_metrics( build_skeleton( self._workflow( )))
        self.assertIsNone( metrics[ "date_completed" ])


if __name__ == "__main__":
    unittest.main()
