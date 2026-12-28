from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import pandas

from pyswark.lib.pydantic import base

from pyswark.gluedb.container.base import BaseContainer
from pyswark.util.execution import ExecutionStatus
from pyswark.workflow.container import builder
from pyswark.workflow.executable.executable import Executable
from pyswark.workflow.executable.execution_details import DETAILS_FILENAME, read_details
from pyswark.workflow.state import State
from pyswark.workflow.step import Step, StepFrame
from pyswark.workflow.step.model import StepModel
from pyswark.workflow.test_support import RaisingStepModel
from pyswark.workflow.workflow import Workflow

from workflow.step.test_step import DictCacheCatalog


class ModelD( base.BaseModel ):
    d: int


class InputV( base.BaseModel ):
    key: str
    v: int


class AddModel( StepModel ):
    a: dict
    b: dict

    def execute( self ):
        return self.Return({ "c": ModelD( d=self.a[ "v" ] + self.b[ "v" ]) })


class CacheableAddModel( StepModel ):
    a: InputV
    b: InputV

    def execute( self ):
        return self.Return({ "c": ModelD( d=self.a.v + self.b.v ) })


def buildFailingExecutableContainer( parent ):
    parent = Path( parent )
    workflow_obj = Workflow(
                steps=[ Step(
                model=RaisingStepModel,
                inputs={ "a": "a", "b": "b" },
                outputs={ "c": "d" },
            )
    ])
    workflow = builder.Workflow( path=parent / "failing-workflow.gluedbc" )
    workflow.postInput( "a.json", { "key": "a", "v": 1 })
    workflow.postInput( "b.json", { "key": "b", "v": 2 })
    workflow.postOutput( "d.pjson" )
    workflow.postWorkflow( workflow_obj )
    return workflow.path


def buildExecutableContainer( parent ):
    """
    Build an Executable-compatible workflow container on disk.
    """
    parent = Path( parent )
    workflow_obj = Workflow(
                steps=[ Step(
                model=AddModel,
                inputs={ "a": "a", "b": "b" },
                outputs={ "c": "d" },
            )
    ])

    workflow = builder.Workflow( path=parent / "example-workflow.gluedbc" )
    workflow.postInput( "a.json", { "key": "a", "v": 1825 })
    workflow.postInput( "b.json", { "key": "b", "v": 410 })
    workflow.postOutput( "d.pjson" )
    workflow.postWorkflow( workflow_obj )
    return workflow.path


def buildCacheableExecutableContainer( parent ):
    parent = Path( parent )
    workflow_obj = Workflow(
        steps=[ Step(
            model=CacheableAddModel,
            inputs={ "a": "a", "b": "b" },
            outputs={ "c": "d" },
        )],
    )
    workflow = builder.Workflow( path=parent / "cacheable-workflow.gluedbc" )
    workflow.postInput( "a.pjson", InputV( key="a", v=1825 ))
    workflow.postInput( "b.pjson", InputV( key="b", v=410 ))
    workflow.postOutput( "d.pjson" )
    workflow.postWorkflow( workflow_obj )
    return workflow.path


class TestExecutable( unittest.TestCase ):
    def setUp( self ):
        self.tempdir = tempfile.mkdtemp()
        self.path = buildExecutableContainer( self.tempdir )
        self.executable = Executable( path=self.path )

    def tearDown( self ):
        shutil.rmtree( self.tempdir )

    def test_run( self ):
        result = self.executable.run()

        self.assertIs( result, self.executable )
        self.assertEqual( self.executable.getStateContainer().outputs.extract( "d" ).d, 2235 )
        self.assertEqual( self.executable.getFramesContainer().extract( "0" ).i, "0" )

    def test_step_frame_execute_captures_model_log_before_failure( self ):
        step  = Step(
            model=RaisingStepModel,
            inputs={ "a": "a", "b": "b" },
            outputs={ "c": "d" },
        )
        frame = step.createFrame( 0 )
        state = State( backend={ "a": { "v": 1 }, "b": { "v": 2 } })

        outputs, error = frame.execute( state )

        self.assertIsNone( outputs )
        self.assertIsInstance( error, ValueError )
        messages = [ r.message for r in frame.executionMetrics.logs ]
        self.assertIn( "raising", messages )
        self.assertIn( "Frame execution failed: ValueError: boom", messages )
        self.assertTrue( messages[ -1 ].startswith( "Frame executed with status=FAIL" ))

    def test_run_persists_frame_logs_list_on_success( self ):
        self.executable.run()
        frame = self.executable.getFramesContainer().extract( "0" )
        self.assertIsInstance( frame.executionMetrics.logs, list )

    def test_run_writes_execution_details_on_success( self ):
        self.executable.run()
        details = read_details( self.path / DETAILS_FILENAME )
        self.assertIsNotNone( details )
        self.assertEqual( len( details.rows ), 1 )
        self.assertEqual( details.rows[ 0 ].status, ExecutionStatus.SUCCESS )
        self.assertFalse( details.rows[ 0 ].cacheHit )
        self.assertEqual( details.rows[ 0 ].model, "AddModel" )

    def test_run_writes_execution_details_on_failure( self ):
        path = buildFailingExecutableContainer( self.tempdir )
        exe  = Executable( path=path )

        with self.assertRaisesRegex( ValueError, "boom" ):
            exe.run()

        details = read_details( path / DETAILS_FILENAME )
        self.assertIsNotNone( details )
        self.assertEqual( len( details.rows ), 1 )
        self.assertEqual( details.rows[ 0 ].status, ExecutionStatus.FAIL )

    def test_run_persists_fail_frame_before_reraise( self ):
        path = buildFailingExecutableContainer( self.tempdir )
        exe  = Executable( path=path )

        with self.assertRaisesRegex( ValueError, "boom" ):
            exe.run()

        fc    = exe.getFramesContainer()
        frame = fc.extract( "0" )
        self.assertEqual( fc.getAttemptedNames(), [ "0"])
        self.assertEqual( frame.executionMetrics.status, ExecutionStatus.FAIL )
        messages = [ r.message for r in frame.executionMetrics.logs ]
        self.assertIn( "raising", messages )
        self.assertIn( "Frame execution failed: ValueError: boom", messages )
        self.assertEqual( messages.index( "Frame execution failed: ValueError: boom" ),
            len( messages ) - 2,
        )
        self.assertTrue( messages[ -1 ].startswith( "Frame executed with status=FAIL" ))
        self.assertFalse( fc.isSuccessful( ))

    def test_run_raises_when_persist_fails( self ):
        with patch.object( type( self.executable.getStateContainer( )), "post", side_effect=RuntimeError( "persist failed" )):
            with self.assertRaisesRegex( RuntimeError, "persist failed" ):
                self.executable.run()

    def test_get_state_reduced_filters_to_required_workflow_inputs( self ):
        reduced = self.executable.getWorkflow().reduceState( State({ "a": 1, "b": 2, "d": 3 }),
        )

        self.assertEqual( reduced.backend, { "a": 1, "b": 2 })

    def test_extract_state_with_names_loads_subset( self ):
        state = self.executable.extractState( names=[ "a", "b"])
        self.assertEqual( set( state.backend.keys( )), { "a", "b" })
        self.assertEqual( state.backend[ "a" ][ "v" ], 1825 )
        self.assertEqual( state.backend[ "b" ][ "v" ], 410 )

    def test_extract_state_all_slots_after_run( self ):
        self.executable.run()
        state = self.executable.extractState()
        self.assertEqual( set( state.backend.keys( )), { "a", "b", "d" })
        self.assertEqual( state.backend[ "d" ].d, 2235 )

    def test_acquire_state_lazy_extract( self ):
        from pyswark.workflow.state import StateFromContainer

        self.executable.run()
        state = self.executable.acquireState()
        self.assertIsInstance( state, StateFromContainer )
        self.assertEqual( state.getNames(), [ "a", "b", "d" ])
        self.assertEqual( state.extract( "d" ).d, 2235 )

    def test_acquire_state_with_names( self ):
        self.executable.run()
        state = self.executable.acquireState( names=[ "d" ])
        self.assertEqual( state.getNames(), [ "d" ])
        self.assertEqual( state.extract( "d" ).d, 2235 )

    def test_extract_frame_and_state_after_run( self ):
        self.executable.run()
        frame, state = self.executable.extractFrameAndState( 0 )
        self.assertEqual( frame.i, "0" )
        self.assertEqual( set( state.backend.keys( )), { "a", "b", "d" })
        self.assertEqual( state.backend[ "d" ].d, 2235 )

    def test_get_summary_dataframe_after_run( self ):
        self.executable.run()
        df = self.executable.getDetails()

        self.assertIsInstance( df, pandas.DataFrame )
        self.assertEqual( len( df ), 1 )
        self.assertEqual( list( df.columns ),
            [ "i", "step", "model", "modelVersion", "effectiveModelVersion",
                "status", "cacheHit", "elapsedSeconds", "peakMemoryGiB", "logLineCount",
                "dateCompleted",
            ],
        )
        row = df.iloc[ 0 ]
        self.assertEqual( row[ "i" ], "0" )
        self.assertEqual( row[ "step" ], "Step" )
        self.assertEqual( row[ "model" ], "AddModel" )
        self.assertIsNone( row[ "modelVersion" ])
        self.assertIsNone( row[ "effectiveModelVersion" ])
        self.assertEqual( row[ "status" ], ExecutionStatus.SUCCESS )
        self.assertGreaterEqual( row[ "elapsedSeconds" ], 0.0 )
        self.assertGreaterEqual( row[ "peakMemoryGiB" ], 0.0 )
        self.assertIsInstance( row[ "dateCompleted" ], str )
        self.assertTrue( row[ "dateCompleted" ])

    def test_get_details_reports_cache_hit_on_second_run( self ):
        cache = DictCacheCatalog()
        path  = buildCacheableExecutableContainer( self.tempdir )
        Executable( path=path ).run( cacheCatalog=cache, consumeCache=True,
            produceCache=True, )
        Executable( path=path ).run( cacheCatalog=cache, consumeCache=True,
            produceCache=True, )

        df = Executable( path=path ).getDetails()
        self.assertEqual( len( df ), 1 )
        self.assertEqual( df.iloc[ 0 ][ "status" ], ExecutionStatus.SUCCESS )
        self.assertTrue( df.iloc[ 0 ][ "cacheHit" ])
        self.assertEqual( df.iloc[ 0 ][ "elapsedSeconds" ], 0.0 )

        frame = Executable( path=path ).getFramesContainer().extract( "0" )
        self.assertEqual( frame.executionMetrics.status, ExecutionStatus.CACHE_HIT )

    def test_run_persists_cache_hit_as_success_with_cache_hit_flag( self ):
        cache = DictCacheCatalog()
        path  = buildCacheableExecutableContainer( self.tempdir )
        Executable( path=path ).run( cacheCatalog=cache, consumeCache=True,
            produceCache=True, )
        Executable( path=path ).run( cacheCatalog=cache, consumeCache=True,
            produceCache=True, )

        details = read_details( path / DETAILS_FILENAME )
        self.assertIsNotNone( details )
        self.assertEqual( details.rows[ 0 ].status, ExecutionStatus.SUCCESS )
        self.assertTrue( details.rows[ 0 ].cacheHit )

    def test_cache_hit_populates_state_outputs_on_new_executable_path( self ):
        cache  = DictCacheCatalog()
        path_a = buildCacheableExecutableContainer( f"{self.tempdir}/run-a" )
        Executable( path=path_a ).run( cacheCatalog=cache, consumeCache=True,
            produceCache=True, )

        path_b = buildCacheableExecutableContainer( f"{self.tempdir}/run-b" )
        exe_b  = Executable( path=path_b )
        exe_b.run( cacheCatalog=cache, consumeCache=True,
            produceCache=True, )

        out_path = exe_b.getStateContainer().outputs.path / "d.pjson"
        self.assertTrue( out_path.exists( ))
        self.assertEqual( exe_b.getStateContainer().outputs.extract( "d" ).d, 2235 )

    def test_workflow_container_thread_pool_matches_base( self ):
        wc = self.executable.workflowContainer
        with wc.getThreadPoolExecutor() as executor:
            self.assertIsInstance( executor, ThreadPoolExecutor )
            self.assertEqual( executor._max_workers, BaseContainer.MAX_WORKERS )

    def test_executable_run_uses_base_container_thread_pool_factory( self ):
        with patch.object( BaseContainer,
            "getThreadPoolExecutor",
            wraps=BaseContainer.getThreadPoolExecutor,
        ) as spy:
            self.executable.run()
        spy.assert_called()

    def test_tear_down_removes_container_dir( self ):
        self.assertTrue( self.path.exists( ))

        self.executable.tearDown()

        self.assertFalse( self.path.exists( ))


if __name__ == "__main__":
    unittest.main()
