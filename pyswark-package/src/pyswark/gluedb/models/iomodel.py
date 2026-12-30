from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from pydantic import Field, field_validator

from pyswark.core import io
from pyswark.core.io import _legacy
from pyswark.lib.pydantic import base


@dataclass(frozen=True)
class _Handle:
    """One side of an :class:`IoModel`, bound to its URI and format."""

    uri: str
    format: str | None
    options: dict = field(default_factory=dict)

    def read(self, **options: Any):
        return _legacy.read(self.uri, self.format, {**self.options, **options})

    def write(self, data, **options: Any):
        return _legacy.write(data, self.uri, self.format, {**self.options, **options})

    def exists(self) -> bool:
        return io.exists(self.uri)

    def delete(self) -> None:
        io.delete(self.uri)


class IoModel( base.BaseModel ):
    """
    Contents model for GlueDb records.

    Defines how data is extracted (read) and loaded (written) for a
    GlueDb record. Supports separate configurations for reading and
    writing operations. ``datahandler`` names a :mod:`pyswark.core.io` format.
    """

    # for extracting (reading)
    uri              : str
    datahandler      : Optional[ str ] = ""
    kw               : Optional[ dict ] = Field( default_factory=lambda: {})

    # for loading (writing)
    uriWrite         : Optional[ str ] = ""
    datahandlerWrite : Optional[ str ] = ""
    kwWrite          : Optional[ dict ] = Field( default_factory=lambda: {})

    @field_validator( 'uri', mode='before' )
    def _uri( cls, uri ):
        if isinstance( uri, Path ):
            return str( uri )
        return uri

    @classmethod
    def fromArgs( cls, uri, datahandler="", kw=None, uriWrite="", datahandlerWrite="", kwWrite=None ):
        """ create the model from args """
        return cls( uri=uri, datahandler=datahandler, kw=kw or {}, uriWrite=uriWrite, datahandlerWrite=datahandlerWrite, kwWrite=kwWrite or {})

    def extract( self ):
        return self.acquireExtract().read()

    def read( self ):
        return self.extract()

    def write( self, data, **kwargs ):
        return self.acquireExtract().write( data, **kwargs )

    def load( self, data, **kwargs ):
        """ the L in ETL - loads the contents into a system """
        return _legacy.write(
            data,
            self.uriWrite or self.uri,
            self.datahandlerWrite or self.datahandler,
            { **( self.kwWrite or {}), **kwargs },
        )

    def acquireExtract( self ):
        return _Handle( self.uri, self.datahandler, dict( self.kw or {}))

    def acquireLoad( self ):
        return _Handle( str( self.uriWrite or self.uri ), self.datahandlerWrite or self.datahandler )
