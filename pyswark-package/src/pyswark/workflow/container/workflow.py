"""
Workflow container composition on top of GlueDb.

`WorkflowContainer` binds three logical resources from a workflow container
root: the workflow definition payload, a `StateContainer`, and a
`FramesContainer`. Validation ensures required entries exist and that reserved
container names are not reused by the container root itself.
"""

from pathlib import Path

from pyswark.gluedb import hub
from pyswark.gluedb.container.base import BaseContainer
from pyswark.workflow.container.frames import FramesContainer
from pyswark.workflow.container.state import StateContainer
from pyswark.workflow.workflow import Workflow


class WorkflowContainer( BaseContainer ):
    """
    Virtual container service for managing a filesystem with structure:

        example-workflow.gluedbc/
        ├── example-workflow.db
        ├── workflow.pjson
        ├── state.gluedbc/
        │   ├── state.db
        │   ├── inputs.gluedbc/
        │   │   ├── inputs.db
        │   │   └── ...
        │   └── outputs.gluedbc/
        │       ├── outputs.db
        │       └── ...
        └── frames.gluedbc/
            ├── frames.db
            ├── 0.pjson
            ├── ...
            └── n.pjson
    """

    path  : Path
    ioHub : hub.IoHub | None = None

    workflow        : Workflow | None = None
    stateContainer  : StateContainer | None  = None
    framesContainer : FramesContainer | None = None

    def validate( self ):
        super().validate()

        reservedNames = [ 'workflow', 'state', 'frames' ]
        self.validateContainerName( reservedNames )

        missing = sorted( set( reservedNames ) - set( self.ioHub.getNames( )))
        if missing:
            raise ValueError( f"workflow not found in container: {self.path}" )

        ioHub      = self.ioHub
        statePath  = self.path / ioHub.acquire( "state" ).uri
        framesPath = self.path / ioHub.acquire( "frames" ).uri

        workflowIo  = ioHub.acquire( "workflow" )
        workflowUri = str( workflowIo.uri )
        if not Path( workflowUri ).is_absolute():
            workflowUri = str( self.path / workflowUri )
            workflowIo  = workflowIo.model_copy( update={ "uri": workflowUri })
        self.workflow = workflowIo.extract()
        self.stateContainer  = self._buildStateContainer( statePath, self.workflow )
        self.framesContainer = self._buildFramesContainer( framesPath, self.workflow )

    @staticmethod
    def _buildStateContainer( path, workflow: Workflow ):
        from pyswark.workflow.container.builder import State
        
        stateBuilder = State( path=path )
        return stateBuilder.asContainer()

    @staticmethod
    def _buildFramesContainer( path, workflow: Workflow ):
        from pyswark.workflow.container.builder import Frames

        framesBuilder = Frames( path=path )
        framesBuilder.ensureFrameSlots( workflow )
        return framesBuilder.asContainer()
