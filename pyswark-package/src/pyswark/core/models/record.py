from typing import Optional

from pydantic import field_validator

from pyswark.lib.pydantic import base

from pyswark.core import _compat

from pyswark.core.models.body import Body
from pyswark.core.models.info import Info


class Record( base.BaseModel ):
    info     : Info
    body     : Body
    id       : Optional[ int ] = None

    @field_validator( 'info', mode='before' ) 
    def _info_before( cls, info ):
        if isinstance( info, dict ):
            info = Info( **info )
        return info

    def to_model( self ):
        """Return the model stored in this record."""
        return self.body.extract()

    acquire = _compat.alias( to_model, 'acquire' )
