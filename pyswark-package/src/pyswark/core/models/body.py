import json
from typing import ClassVar, Optional

from pydantic import field_validator, model_validator
from sqlmodel import SQLModel, Field, Relationship

from pyswark.lib.pydantic import base
from pyswark.lib.pydantic.ser_des import fromDict

from pyswark.core.models import mixin


class Body( base.BaseModel, mixin.TypeCheck ):
    """Base class for record body."""
    Base     : ClassVar[ str | type ] = base.BaseModel.getUri()
    model    : str
    contents : str
    version  : int | None = None

    @model_validator( mode='before' )
    @classmethod
    def _before( cls, kw ):
        """Handle dict input, BaseModel instance input, and optional version."""
        model    = kw.get( 'model' )
        contents = kw.get( 'contents' )
        version  = kw.get( 'version' )

        if not isinstance( model, str ) and cls.isInstance( model, cls.Base ):
            envelope = model.toDict()
            model    = envelope.get( 'model' )
            contents = envelope.get( 'contents' )
            if version is None and isinstance( contents, dict ):
                version = contents.get( 'version' )

        if isinstance( contents, dict ):
            if version is None:
                version = contents.get( 'version' )
            contents = json.dumps( contents )

        return { 
            'model'    : model,
            'contents' : contents,
            'version'  : version,
        }

    @field_validator( 'model', mode='after' )
    def _model_after( cls, model ):
        cls.checkIfSubclass( model, cls.Base )
        return model

    def extract( self ):
        payload = { 
            'model'    : self.model,
            'contents' : json.loads( self.contents ),
        }
        if self.version is not None and 'version' not in payload[ 'contents' ]:
            payload[ 'contents' ][ 'version' ] = self.version
        return fromDict( payload )

    def asSQLModel( self ):
        return BodySQLModel(
            model    = self.model,
            contents = self.contents,
            version  = self.version,
        )


class BodySQLModel( SQLModel, table=True ):
    """
    Record body - SQLModel version of pyswark.core.models.body.Body

    Stores the model class path and serialized contents.
    Optional ``version`` mirrors ``contents.version`` when present.
    """
    id       : Optional[ int ] = Field( default=None, primary_key=True )
    model    : str
    contents : str
    version  : int | None = Field( default=None )

    record : Optional[ "pyswark.core.models.record.RecordSQLModel" ] = Relationship( back_populates="body" )

    def asModel( self ):
        if self.model is None:
            raise ValueError( f"catalog body id={self.id!r} has no model URI" )
        return Body(
            model    = self.model,
            contents = self.contents,
            version  = self.version,
        )
