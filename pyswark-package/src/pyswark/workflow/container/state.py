"""
State container composition for workflow I/O.

`StateContainer` composes two `SimpleContainer` instances (`inputs`, `outputs`)
under a state root and routes extract/post operations by name. It enforces that
input and output namespaces do not overlap, providing a clear read/write
boundary for executable workflows.
"""

from pathlib import Path

from pyswark.gluedb import hub
from pyswark.gluedb.container.base import BaseContainer
from pyswark.gluedb.container.simple import SimpleContainer


class StateContainer( BaseContainer ):
    """
    Virtual container service for managing a filesystem with structure:

        state.gluedbc/
        ├── state.db
        ├── inputs.gluedbc/
        │   └── inputs.db
        |   └── ...
        └── outputs.gluedbc/
            └── outputs.db
            └── ...

    """

    path  : Path
    ioHub : hub.IoHub | None = None

    inputs  : SimpleContainer | None = None
    outputs : SimpleContainer | None = None

    def validate( self ):
        super().validate()
        self.validateContainerName([ 'inputs', 'outputs'])

        ioHub       = self.ioHub
        inputsPath  = self.path / ioHub.get_model( "inputs" ).uri
        outputsPath = self.path / ioHub.get_model( "outputs" ).uri

        inputs  = SimpleContainer( path=inputsPath )
        outputs = SimpleContainer( path=outputsPath )

        inputNames  = set( inputs.getNames( ))
        outputNames = set( outputs.getNames( ))
        commonNames = inputNames & outputNames
        if commonNames:
            raise ValueError( f"inputs and outputs have common names: {commonNames}" )

        self.inputs  = inputs
        self.outputs = outputs

    def getNames( self ):
        return self.inputs.getNames() + self.outputs.getNames()

    def extract( self, name ):
        if name in self.inputs.getNames():
            return self.inputs.extract( name )
        elif name in self.outputs.getNames():
            return self.outputs.extract( name )
        else:
            raise ValueError( f"name not found in inputs or outputs: {name}" )

    def post( self, obj, name ):
        if name in self.inputs.getNames():
            self.inputs.post( obj, name )
        elif name in self.outputs.getNames():
            self.outputs.post( obj, name )
        else:
            raise ValueError( f"name not found in inputs or outputs: {name}" )
