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
        return self.ioHub.getNames()
        
    def extract( self, name ):
        ioModel = self.ioHub.acquire( name )
        ioModel.uri = self.path / ioModel.uri
        return ioModel.extract()

    def post( self, obj, name ):
        if name not in self.getNames():
            raise ValueError( f'{name=} write handler not specified in container={self.path}' )

        ioModel = self.ioHub.acquire( name )
        ioModel.uriWrite = self.path / ioModel.uri
        ioModel.load( obj )
