from pathlib import Path
import random

from pyswark.gluedb.container import builder as gluedb_builder
from pyswark.workflow.container import builder


def sample_payloads( names: str = "abc", seed: int = 42 ) -> dict[ str, dict ]:
    rng = random.Random( seed )
    return { 
        name: { "key": name, "v": rng.randint( 1, 10_000 ) }
        for name in names
    }


def buildSimpleContainer( parent, container_name: str = "sample.gluedbc", input_names: str = "abc", output_names: str = "d" ):
    simple = gluedb_builder.Simple( path=Path( parent ) / container_name )

    for name, payload in sample_payloads( input_names ).items():
        simple.post( f"{name}.json", payload )

    for name in output_names:
        simple.post( f"{name}.pjson" )

    return simple


def buildStateContainer( parent, output_names: str = "d", input_names: str = "abc", container_name: str = "state.gluedbc" ):
    state = builder.State( path=Path( parent ) / container_name )

    for name, payload in sample_payloads( input_names ).items():
        state.postInput( f"{name}.json", payload )

    for name in output_names:
        state.postOutput( f"{name}.pjson" )

    return state


def buildWorkflowContainer( parent, workflow_obj, frame_names: str | None = "012", state_output_names: str = "d", state_input_names: str = "abc", container_name: str = "example-workflow.gluedbc" ):
    workflow = builder.Workflow( path=Path( parent ) / container_name )

    for name, payload in sample_payloads( state_input_names ).items():
        workflow.postInput( f"{name}.json", payload )

    for name in state_output_names:
        workflow.postOutput( f"{name}.pjson" )

    frames = None
    if frame_names is not None:
        frames = builder.Frames( path=workflow.path / "frames.gluedbc" )
        for name in frame_names:
            frames._postIo( f"{name}.pjson" )

    workflow.postWorkflow( workflow_obj )

    return workflow, frames
