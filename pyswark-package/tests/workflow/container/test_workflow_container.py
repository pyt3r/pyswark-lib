from pathlib import Path
import shutil
import tempfile
import unittest

from pyswark.lib.pydantic import base

from pyswark.workflow.container import builder
from pyswark.workflow.container.workflow import WorkflowContainer

from workflow.container.helpers import buildWorkflowContainer


class WorkflowMeta( base.BaseModel ):
    name: str
    version: int


class Frame0( base.BaseModel ):
    i: int


class OutputD( base.BaseModel ):
    d: int


class WorkflowTestCases( unittest.TestCase ):
    def setUp( self ):
        self.tempdir = tempfile.mkdtemp()
        workflowBuilder, _ = buildWorkflowContainer( self.tempdir,
            workflow_obj=WorkflowMeta( name="example-workflow", version=1 ),
        )
        self.workflow_root = workflowBuilder.path
        self.workflow = WorkflowContainer( path=self.workflow_root )

    def tearDown( self ):
        shutil.rmtree( self.tempdir )

    def test_layout_has_expected_nested_hubs( self ):
        root = self.workflow_root
        self.assertTrue((root / "example-workflow.db" ).exists( ))
        self.assertTrue((root / "workflow.pjson" ).exists( ))
        self.assertTrue((root / "state.gluedbc" / "state.db" ).exists( ))
        self.assertTrue((root / "frames.gluedbc" / "frames.db" ).exists( ))

    def test_after_builds_state_and_frames_containers( self ):
        self.assertIsNotNone( self.workflow.stateContainer )
        self.assertIsNotNone( self.workflow.framesContainer )
        self.assertEqual( self.workflow.stateContainer.getNames(), [ "a", "b", "c", "d"])
        self.assertEqual( self.workflow.framesContainer.getNames(), [ "0", "1", "2"])

    def test_validate_extracts_workflow_payload( self ):
        data = self.workflow.workflow
        self.assertEqual( data.name, "example-workflow" )
        self.assertEqual( data.version, 1 )

    def test_post_frame_zero_and_output_d_round_trip( self ):
        frame0 = Frame0( i=0 )
        output_d = OutputD( d=7 )

        self.workflow.framesContainer.postFrame( frame0 )
        self.workflow.stateContainer.post( output_d, "d" )

        self.assertEqual( self.workflow.framesContainer.extract( "0" ), frame0 )
        self.assertEqual( self.workflow.stateContainer.extract( "d" ), output_d )

    def test_missing_workflow_record_raises( self ):
        badWorkflow = builder.Workflow( path=Path( self.tempdir ) / "bad" / "example-workflow.gluedbc" )
        with self.assertRaises( ValueError ) as ctx:
            WorkflowContainer( path=badWorkflow.path )
        self.assertIn( "workflow not found", str( ctx.exception ))
