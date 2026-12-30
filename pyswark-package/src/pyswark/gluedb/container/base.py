"""
GlueDb base container services.

This module defines `BaseContainer`, the shared validation/bootstrap layer for
filesystem-backed GlueDb containers. It validates container paths, resolves or
writes the root `*.db` hub file, checks for duplicate/extra entries, and
provides common tree/debug helpers used by container specializations.
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
from typing import ClassVar

from pydantic import field_validator, model_validator

from pyswark.lib.pydantic import base

from pyswark.gluedb import hub


def _stem( name: str ) -> str:
    """Return the part of a file name before its first dot."""
    return name.partition( "." )[ 0 ]


class Base( base.BaseModel ):
    path       : Path
    ioHub      : hub.IoHub | None = None
    ioName     : str | None = None
    ioFileName : str | None = None
    ioHubPath  : Path | None = None


    @field_validator( "path", mode="before" ) 
    def _path( cls, path ):
        return Path( path ) if isinstance( path, str ) else path

    @model_validator( mode="after" ) 
    def _after( self ):
        self.validate()
        return self

    def validate( self ):
        self._setIoNames()
        self.ioHub = self._ioHub_after( self.ioHub, self.path )

    def _setIoNames( self ):
        self.ioName     = self.getNameFromUri( self.path )
        ioFileName      = f"{self.ioName}.db"
        self.ioHubPath  = self.path / ioFileName

    def getNameFromUri( self, uri ):
        return _stem( Path( uri ).name )

    def _ioHub_after( self, ioHub, path ):
        name      = self.ioName        
        ioHubPath = self.ioHubPath

        dirNames = self.getDirNames()

        dupes = self._getIoDupes( dirNames )
        if dupes:
            raise ValueError( f"Invalid Container for {path}, duplicate names found: {dupes}" )

        ioHub = self._getIoHub( ioHub, ioHubPath, name, dirNames )
        if not ioHub:
            raise ValueError( f"Invalid Container for {path}, {name} not found in {dirNames}" )

        extraNames = self._getIoExtras( ioHub, name, dirNames )
        if extraNames:
            raise ValueError( f"Invalid Container for {path}, extra names found: {extraNames}" )

        return ioHub

    @staticmethod
    def _getIoDupes( dirNames ):
        seen  = set()
        dupes = [ e for e in dirNames if e in seen or seen.add( e ) ]
        seen  = set()
        return [ e for e in dupes if e not in seen and not seen.add( e ) ]

    @staticmethod
    def _getIoHub( ioHub, ioHubPath, name, dirNames ):
        from pyswark.gluedb import hub

        if ioHub is not None:
            need_persist = (
                ioHub.catalogPath is None
                or not ioHubPath.exists()
                or Path( ioHub.catalogPath ).resolve() != ioHubPath.resolve()
            )
            if need_persist:
                source_records = list( ioHub.records )
                target = hub.IoHub.open( ioHubPath )
                target.put_many( source_records )
                if ioHub is not target:
                    ioHub.close()
                ioHub = target
        elif ioHubPath.exists():
            ioHub = hub.IoHub.open( ioHubPath )

        return ioHub

    @staticmethod
    def _getIoExtras( ioHub, name, dirNames ):
        dirNames = [ e for e in dirNames if e != name ]
        hubNames = ioHub.names()
        return sorted( set( dirNames ) - set( hubNames ))

    def getDirNames( self ):
        hub_file = f"{self.ioName}.db" if self.ioName else None
        return [
            _stem( e.name )
            for e in self.path.iterdir()
            if not e.name.startswith( "." )
            and not e.name.endswith(( "-shm", "-wal" ))
            and ( hub_file is None or e.name != hub_file )
        ]

    def tree( self ):
        """Print the container tree using box-drawing characters."""
        root = self.path
        print( f"{root.name}/" )
        self._tree( root, prefix="" )

    @classmethod
    def _tree( cls, path, prefix="" ):
        entries = sorted( path.iterdir(), key=lambda e: (not e.is_dir(), e.name ))

        for idx, entry in enumerate( entries ):
            is_last = idx == len( entries ) - 1
            branch = "└── " if is_last else "├── "
            suffix = "/" if entry.is_dir() else ""
            print( f"{prefix}{branch}{entry.name}{suffix}" )

            if entry.is_dir():
                child_prefix = f"{prefix}{'    ' if is_last else '│   '}"
                cls._tree( entry, prefix=child_prefix )

    def validateContainerName( self, reservedNames: list[ str ]):
        name = _stem( self.path.name )
        if name in reservedNames:
            raise ValueError( f"{name=} is reserved" )

    def tearDown( self ):
        """Remove the workflow container tree from disk."""
        shutil.rmtree( self.path, ignore_errors=True )


class BaseContainer( Base ):
    """A base container service to manage persistence of ioHub data."""

    MAX_WORKERS: ClassVar[ int ] = 10

    @field_validator( "path", mode="before" ) 
    def _path_after( cls, path ):
        path = Path( path )

        if not path.exists():
            raise ValueError( f"Container path {path} does not exist" )

        if not path.is_dir():
            raise ValueError( f"Container path {path} is not a directory" )

        return path

    @classmethod
    def getThreadPoolExecutor( cls ):
        return ThreadPoolExecutor( max_workers=cls.MAX_WORKERS )

    def getNames( self ):
        raise NotImplementedError

    def extract( self, name ):
        raise NotImplementedError

    def post( self, obj, name ):
        raise NotImplementedError

    def postWithThreadPoolExecutor( self, payload, executor ):
        """ posts many objects to the state container """
        futures = []
        for name, obj in payload.items():
            futures.append( executor.submit( self.post, obj, name ))
        return futures
