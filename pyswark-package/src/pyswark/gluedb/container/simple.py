"""
Simple GlueDb container implementation.

`SimpleContainer` is the leaf container abstraction for named objects persisted
within a single directory. Names are resolved through `IoHub`, and read/write
operations are mapped onto concrete filesystem paths under `path`.
"""

from pathlib import Path

from pyswark.gluedb import hub
from pyswark.gluedb.container.base import BaseContainer


class SimpleContainer( BaseContainer ):
    """
    Virtual container service for managing a filesystem with structure:

        path/
        ├── container.db
        ├── ...
        └── ...
    """

    path  : Path
    ioHub : hub.IoHub | None = None

    def getNames( self ):
        return self.ioHub.names()
        
    def extract( self, name ):
        return self._slot( name ).read()

    def post( self, obj, name ):
        if name not in self.getNames():
            raise ValueError( f'{name=} write handler not specified in container={self.path}' )

        self._slot( name ).write( obj )

    def _slot( self, name ):
        ioModel = self.ioHub.get_model( name )
        return ioModel.model_copy( update={ "uri": str( self.path / ioModel.uri ), "target": None })
