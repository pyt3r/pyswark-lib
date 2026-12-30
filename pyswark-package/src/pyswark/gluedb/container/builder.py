from __future__ import annotations

from pathlib import Path

from pydantic import field_validator

from pyswark.gluedb import hub
from pyswark.gluedb.container.base import Base as ContainerBase
from pyswark.gluedb.container.simple import SimpleContainer


class Base( ContainerBase ):
    path  : Path
    ioHub : hub.IoHub | None = None

    @field_validator( "path", mode="after" ) 
    def _path_after( cls, path ):
        if not path.exists():
            path.mkdir( parents=True, exist_ok=True )

        if not path.is_dir():
            raise ValueError( f"Container path {path} is not a directory" )

        return path

    def validate( self ):
        self._setIoNames()
        if self.ioHub is None:
            self.ioHub = self._getInitialIoHub()
        self.ioHub = self._ioHub_after( self.ioHub, self.path )

    def _getInitialIoHub( self ) -> hub.IoHub:
        return hub.IoHub.open( self.ioHubPath )

    def asContainer( self ):
        raise NotImplementedError


class Simple( Base ):
    """Simple container builder."""

    def getNames( self ):
        return self.ioHub.names()

    def asContainer( self ):
        return SimpleContainer( path=self.path, ioHub=self.ioHub )

    def _ensureChild( self, name, uri ):
        self._ensureChildren([ ( name, uri )])

    def _ensureChildren( self, pairs ):
        for name, uri in pairs:
            if self.ioHub.get( name ) is None:
                self._postIo( uri )

    def post( self, uri, obj=None, **ioKwargs ):
        self.postIo( uri, **ioKwargs )
        if obj is not None:
            name = self.getNameFromUri( uri )
            self.postObj( obj, name )

    def postIo( self, uri, **ioKwargs ):
        self._postIo( uri, **ioKwargs )

    def _postIo( self, uri, **ioKwargs ):
        name = self.getNameFromUri( uri )

        record  = self.ioHub.get( name )
        ioModel = record.to_model() if record else None
        if ioModel:
            saved = ioModel.model_dump( mode="json", exclude_none=True )
            if "datahandler" in ioKwargs:
                saved.pop( "format", None )
            ioKwargs = { **saved, **ioKwargs }

        ioKwargs[ "uri" ] = uri
        self.ioHub.put( ioKwargs, name=name )

    def postObj( self, obj, name ):
        record = self.ioHub.get( name )
        if not record:
            raise ValueError( f"{name=} not found in container={self.path}" )

        ioModel = record.to_model()
        ioModel.model_copy( update={ "uri": str( self.path / ioModel.uri ), "target": None }).write( obj )
