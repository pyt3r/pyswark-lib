"""
Unit tests for :class:`pyswark.workflow.container.frames.FramesContainer`
completion and execution tracking helpers.
"""

from concurrent.futures import ThreadPoolExecutor
import shutil
import tempfile
import unittest

import pandas
from pandas.testing import assert_frame_equal

from pyswark.gluedb.container.base import BaseContainer
from pyswark.util.execution import ExecutionLogRecord, ExecutionMetrics, ExecutionStatus
from pyswark.workflow.executable.executable import Executable
from pyswark.workflow.step import Step
from pyswark.workflow.workflow import Workflow

from workflow.executable.test_executable import AddModel, buildExecutableContainer


class TestFramesContainerCompletion( unittest.TestCase ):
    """Single-step executable fixture: one frame slot ``0``."""

    def setUp( self ):
        self.tempdir = tempfile.mkdtemp()
        self.path = buildExecutableContainer( self.tempdir )
        self.executable = Executable( path=self.path )

    def tearDown( self ):
        shutil.rmtree( self.tempdir )

    def test_get_last_attempted_none_before_frame_files_exist( self ):
        fc = self.executable.getFramesContainer()
        self.assertIsNone( fc.getLastAttempted( ))

    def test_get_attempted_names_empty_before_frame_files( self ):
        fc = self.executable.getFramesContainer()
        self.assertEqual( fc.getAttemptedNames(), [])

    def test_is_complete_false_before_execution( self ):
        self.assertFalse( self.executable.getFramesContainer().isComplete( ))

    def test_after_execute_completion_helpers( self ):
        self.executable.run()
        fc = self.executable.getFramesContainer()
        self.assertTrue( fc.isComplete( ))
        self.assertEqual( fc.getAttemptedNames(), [ "0"])
        last = fc.getLastAttempted()
        self.assertIsNotNone( last )
        self.assertEqual( last.i, "0" )

    def test_extract_normalizes_index_types( self ):
        self.executable.run()
        fc = self.executable.getFramesContainer()
        f = fc.extract( "0" )
        self.assertEqual( fc.extract( 0 ).i, f.i )
        self.assertEqual( fc.extract( 0.0 ).i, f.i )

    def test_get_execution_summary_uses_container_thread_pool_by_default( self ):
        self.executable.run()
        fc = self.executable.getFramesContainer()
        df = fc.getExecutionSummary()

        self.assertIsInstance( df, pandas.DataFrame )
        self.assertEqual( len( df ), 1 )
        self.assertEqual( list( df.columns ),
            [ "i", "step", "model", "modelVersion", "effectiveModelVersion",
                "status", "cacheHit", "elapsedSeconds", "peakMemoryGiB", "logLineCount",
                "dateCompleted",
            ],
        )
        self.assertEqual( df.iloc[ 0 ][ "i" ], "0" )
        self.assertEqual( df.iloc[ 0 ][ "model" ], "AddModel" )
        self.assertIsNone( df.iloc[ 0 ][ "modelVersion" ])
        self.assertIsNone( df.iloc[ 0 ][ "effectiveModelVersion" ])
        self.assertEqual( df.iloc[ 0 ][ "status" ], ExecutionStatus.SUCCESS )

    def test_get_execution_summary_explicit_executor_matches_omitted( self ):
        self.executable.run()
        fc = self.executable.getFramesContainer()
        df_default = fc.getExecutionSummary()
        with ThreadPoolExecutor( max_workers=2 ) as injected:
            df_injected = fc.getExecutionSummary( injected )
        assert_frame_equal( df_default, df_injected )

    def test_get_thread_pool_executor_uses_base_max_workers( self ):
        fc = self.executable.getFramesContainer()
        with fc.getThreadPoolExecutor() as executor:
            self.assertIsInstance( executor, ThreadPoolExecutor )
            self.assertEqual( executor._max_workers, BaseContainer.MAX_WORKERS )

    def test_after_execute_is_successful_and_succeeded_names( self ):
        self.executable.run()
        fc = self.executable.getFramesContainer()
        self.assertEqual( fc.getAttemptedNames(), [ "0"])
        self.assertEqual( fc.getSucceededNames(), [ "0"])
        self.assertTrue( fc.isSuccessful( ))

    def test_frame_metrics_logs_round_trip( self ):
        workflow = Workflow(
                    steps=[ Step(
                    model=AddModel,
                    inputs={ "a": "a", "b": "b" },
                    outputs={ "c": "d" },
                )
        ])
        fc = self.executable.getFramesContainer()
        frame = workflow.createFrame( 0 )
        frame.executionMetrics = ExecutionMetrics(
            status=ExecutionStatus.SUCCESS,
            elapsedSeconds=0.01,
            peakMemoryGiB=0.0,
            logs=[ ExecutionLogRecord( timestamp="2026-05-18T00:00:00+00:00",
                    level="INFO",
                    logger="pyswark",
                    message="persisted-line",
                )
            ],
        )
        fc.postFrame( frame )
        loaded = fc.extract( "0" )
        self.assertEqual( len( loaded.executionMetrics.logs ), 1 )
        self.assertEqual( loaded.executionMetrics.logs[ 0 ].message, "persisted-line" )

    def test_get_execution_summary_tolerates_missing_metrics( self ):
        workflow = Workflow(
            steps=[ Step(
                model=AddModel,
                inputs={ "a": "a", "b": "b" },
                outputs={ "c": "d" },
            )],
        )
        fc = self.executable.getFramesContainer()
        frame = workflow.createFrame( 0 )
        fc.postFrame( frame )

        df = fc.getExecutionSummary()
        self.assertEqual( len( df ), 1 )
        self.assertIsNone( df.iloc[ 0 ][ "status" ])
        self.assertEqual( df.iloc[ 0 ][ "logLineCount" ], 0 )
        self.assertIsNone( df.iloc[ 0 ][ "dateCompleted" ])

    def test_fail_frame_is_attempted_not_succeeded( self ):
        from pyswark.workflow.executable.execution_details import (
            DETAILS_FILENAME,
            ExecutionDetailRow,
            ExecutionDetails,
            write_details,
        )

        workflow = Workflow(
                    steps=[ Step(
                    model=AddModel,
                    inputs={ "a": "a", "b": "b" },
                    outputs={ "c": "d" },
                )
        ])
        fc = self.executable.getFramesContainer()
        frame = workflow.createFrame( 0 )
        frame.executionMetrics = ExecutionMetrics(
            status=ExecutionStatus.FAIL,
            elapsedSeconds=0.01,
            peakMemoryGiB=0.0,
        )
        fc.postFrame( frame )
        write_details( fc.path.parent / DETAILS_FILENAME, ExecutionDetails( rows=[
            ExecutionDetailRow(
                i              = 0,
                status         = ExecutionStatus.FAIL,
                elapsedSeconds = 0.01,
                peakMemoryGiB  = 0.0,
            ),
        ]))

        self.assertEqual( fc.getAttemptedNames(), [ "0"])
        self.assertEqual( fc.getSucceededNames(), [])
        self.assertTrue( fc.isComplete( ))
        self.assertFalse( fc.isSuccessful( ))
        self.assertEqual( fc.getLastAttempted().executionMetrics.status,
            ExecutionStatus.FAIL,
        )
