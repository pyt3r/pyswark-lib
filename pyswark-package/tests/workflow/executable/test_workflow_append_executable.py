"""Executable tests for appended workflows and frame-cache reuse."""

import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Any

from pyswark.lib.pydantic import base

from pyswark.util.execution import ExecutionStatus
from pyswark.workflow.container import builder
from pyswark.workflow.container.patch import upgradeWorkflowContainer
from pyswark.workflow.executable.executable import Executable
from pyswark.workflow.step import Step
from pyswark.workflow.step.model import StepModel
from pyswark.workflow.workflow import Workflow

from workflow.executable.test_executable import DictCacheCatalog, InputV


class ModelD( base.BaseModel ):
    d: int


class CacheableProduceModel( StepModel ):
    a: InputV

    def execute( self ):
        return self.Return({ "out": ModelD( d=self.a.v ) })


class CacheableConsumeModel( StepModel ):
    mid: Any

    def execute( self ):
        d = self.mid.d if hasattr( self.mid, "d" ) else self.mid[ "d" ]
        return self.Return({ "final": ModelD( d=d + 100 ) })


def _workflow_a() -> Workflow:
    return Workflow( steps=[
        Step(
            model=CacheableProduceModel,
            inputs={ "a": "a" },
            outputs={ "out": "mid" },
        ),
    ])


def _workflow_b() -> Workflow:
    return Workflow( steps=[
        Step(
            model=CacheableConsumeModel,
            inputs={ "mid": "mid" },
            outputs={ "final": "final" },
        ),
    ])


def _build_container( parent: Path, workflow_obj: Workflow ) -> Path:
    workflow = builder.Workflow( path=parent / "append-test.gluedbc" )
    workflow.postInput( "a.pjson", InputV( key="a", v=7 ))
    workflow.postOutput( "mid.pjson" )
    workflow.postOutput( "final.pjson" )
    workflow.postWorkflow( workflow_obj )
    return workflow.path


class TestWorkflowAppendExecutable( unittest.TestCase ):

    def setUp( self ):
        self.tempdir = tempfile.mkdtemp()

    def tearDown( self ):
        shutil.rmtree( self.tempdir )

    def test_appended_run_reuses_cache_for_first_segment( self ):
        cache   = DictCacheCatalog()
        path_a  = _build_container( Path( self.tempdir ) / "a", _workflow_a())
        Executable( path=path_a ).run(
            cacheCatalog=cache,
            consumeCache=True,
            produceCache=True,
        )

        combined = _workflow_a().appendWorkflow( _workflow_b())
        path_ab  = _build_container( Path( self.tempdir ) / "ab", combined )
        exe      = Executable( path=path_ab )
        exe.run( cacheCatalog=cache, consumeCache=True, produceCache=True )

        details = exe.getDetails()
        self.assertEqual( len( details ), 2 )
        self.assertEqual( details.iloc[ 0 ][ "model" ], "CacheableProduceModel" )
        self.assertTrue( details.iloc[ 0 ][ "cacheHit" ])
        self.assertEqual( details.iloc[ 0 ][ "status" ], ExecutionStatus.SUCCESS )
        self.assertFalse( details.iloc[ 1 ][ "cacheHit" ])
        self.assertEqual( exe.getStateContainer().outputs.extract( "final" ).d, 107 )  # 7 + 100

    def test_upgrade_container_extends_frames_and_runs_appended_workflow( self ):
        path     = _build_container( Path( self.tempdir ), _workflow_a())
        combined = _workflow_a().appendWorkflow( _workflow_b())
        upgradeWorkflowContainer( path, combined )

        exe = Executable( path=path )
        exe.run()
        self.assertEqual( exe.getWorkflow().steps.__len__(), 2 )
        self.assertEqual( set( exe.getFramesContainer().getNames()), { "0", "1" })
        self.assertEqual( exe.getStateContainer().outputs.extract( "final" ).d, 107 )  # 7 + 100


if __name__ == "__main__":
    unittest.main()
