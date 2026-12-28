from pathlib import Path
import shutil
import tempfile
from typing import ClassVar
import unittest

from pyswark.lib.pydantic import base

from pyswark.workflow.container import builder
from pyswark.workflow.executable.executable import Executable
from pyswark.workflow.step import Step, StepModel
from pyswark.workflow.step.model import IODef
from pyswark.workflow.workflow import Workflow


class OutputModel( base.BaseModel ):
    clean: int


class NoopModel( StepModel ):
    uri: str

    ioDefs: ClassVar[ dict[ str, IODef ] ] = { 
        "uri": IODef( extension="txt" ),
    }

    def execute( self ):
        return self.Return({ "clean": OutputModel( clean=len( self.uri )) })


class BuilderTestCases( unittest.TestCase ):
    def setUp( self ):
        self.tempdir = tempfile.mkdtemp()
        self.base_path = Path( self.tempdir )

    def tearDown( self ):
        shutil.rmtree( self.tempdir )

    def test_state_builder_creates_valid_state_container( self ):
        state = builder.State( path=self.base_path / "state.gluedbc" )

        state.postInput( "uri.txt", "file:///tmp/schedule.html" )
        state.postOutput( "clean.pjson", OutputModel( clean=7 ))

        container = state.asContainer()

        self.assertEqual( container.inputs.extract( "uri" ), "file:///tmp/schedule.html" )
        self.assertEqual( container.outputs.extract( "clean" ), OutputModel( clean=7 ))

    def test_state_post_from_state_schema( self ):
        workflow_model = Workflow( steps=[ Step( model="workflow.container.test_container_builder.NoopModel",
                    inputs={ "uri": "uri" },
                    outputs={ "clean": "clean" },
                )
        ])
        schema = workflow_model.getStateSchema()
        state = builder.State( path=self.base_path / "state.gluedbc" )
        state.postFromStateSchema( schema,
            input_objects={ "uri": "file:///tmp/schedule.html" },
            output_objects={ "clean": OutputModel( clean=9 ) },
        )
        container = state.asContainer()
        self.assertEqual( container.inputs.extract( "uri" ), "file:///tmp/schedule.html" )
        self.assertEqual( container.outputs.extract( "clean" ), OutputModel( clean=9 ))

    def test_workflow_post_from_state_schema_requires_workflow_or_schema( self ):
        workflow = builder.Workflow( path=self.base_path / "example-workflow.gluedbc" )
        with self.assertRaises( TypeError ):
            workflow.postFromStateSchema()

    def test_frames_builder_creates_valid_frames_container( self ):
        frames = builder.Frames( path=self.base_path / "frames.gluedbc" )
        for name in "012":
            frames.postIo( f"{name}.pjson" )

        container = frames.asContainer()

        self.assertEqual( container.getNames(), [ "0", "1", "2"])

    def test_frames_ensure_frame_slots_adds_missing_indices( self ):
        workflow_model = Workflow( steps=[
            Step( model="workflow.container.test_container_builder.NoopModel",
                inputs={ "uri": "uri" },
                outputs={ "clean": "clean" },
            ),
            Step( model="workflow.container.test_container_builder.NoopModel",
                inputs={ "clean": "uri" },
                outputs={ "clean": "clean2" },
            ),
        ])
        frames = builder.Frames( path=self.base_path / "frames.gluedbc" )
        frames.postIo( "0.pjson" )
        frames.ensureFrameSlots( workflow_model )
        self.assertEqual( sorted( frames.getNames()), [ "0", "1" ])

    def test_workflow_builder_defers_frames_to_executable( self ):
        workflow_model = Workflow( steps=[ Step( model="workflow.container.test_container_builder.NoopModel",
                    inputs={ "uri": "uri" },
                    outputs={ "clean": "clean" },
                )
        ])
        workflow = builder.Workflow( path=self.base_path / "example-workflow.gluedbc" )

        workflow.postFromStateSchema( workflow_model,
            input_objects={ "uri": "file:///tmp/schedule.html" },
            output_objects={ "clean": OutputModel( clean=7 ) },
        )
        workflow.postWorkflow( workflow_model )

        self.assertIsNotNone( workflow.ioHub.get( "frames" ))
        self.assertEqual( builder.Frames( path=workflow.path / "frames.gluedbc" ).getNames(),
            [],
        )

        container = Executable( path=workflow.path )

        self.assertEqual( container.getWorkflow().steps[ 0 ].model, workflow_model.steps[ 0 ].model )
        self.assertEqual( container.getStateContainer().inputs.extract( "uri" ),
            "file:///tmp/schedule.html",
        )
        clean = container.getStateContainer().outputs.extract( "clean" )
        self.assertEqual( clean.clean, 7 )
        self.assertEqual( type( clean ).__name__, "OutputModel" )
        self.assertEqual( container.getFramesContainer().getNames(), [ "0"])


if __name__ == "__main__":
    unittest.main()
