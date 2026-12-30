from typing import ClassVar

from pydantic import ValidationError

from pyswark.core import io
from pyswark.lib.pydantic import base as pydantic_base

from pyswark.gluedb import db
from pyswark.sekrets.models import base, generic


class Db( db.Base ):
    FALLBACK : ClassVar[ type[ base.Sekret ] ] = generic.Sekret
    allowed_models = ( base.Sekret, )

    def _to_record( self, obj, name ):
        if isinstance( obj, pydantic_base.BaseModel ):
            return super()._to_record( obj, name )

        parsed = obj
        if isinstance( parsed, str ):
            try:
                parsed = io.parse( parsed )
            except ValueError:
                pass
            if isinstance( parsed, list ) and len( parsed ) == 1:
                parsed = parsed[ 0 ]

        if isinstance( parsed, dict ):
            name = parsed.get( 'name', name )
            try:
                obj = self.FALLBACK( **{ k: v for k, v in parsed.items() if k != 'name' })
            except ValidationError:
                pass
        return super()._to_record( obj, name )
