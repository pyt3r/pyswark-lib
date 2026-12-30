from typing import Optional

from pydantic import field_validator
from sqlmodel import SQLModel, Field, Relationship

from pyswark.lib.pydantic import base

from pyswark.core import _compat

from pyswark.core.models.body import Body, BodySQLModel
from pyswark.core.models.info import Info, InfoSQLModel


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

    def asSQLModel( self ):
        return RecordSQLModel(
            info = self.info.asSQLModel(), 
            body = self.body.asSQLModel(),
        )


class RecordSQLModel( SQLModel, table=True ):
    """
    Main record - SQLModel version of pyswark.core.models.record.Record
    
    Combines Info (metadata) and Body (content) with database relationships.
    """
    
    id      : Optional[ int ] = Field( default=None, primary_key=True )
    info_id : Optional[ int ] = Field( default=None, foreign_key="infosqlmodel.id" )
    body_id : Optional[ int ] = Field( default=None, foreign_key="bodysqlmodel.id" )
    
    # Relationships (module aliases avoid shadowing)
    info : InfoSQLModel = Relationship( back_populates="record" )
    body : BodySQLModel = Relationship( back_populates="record" )

    def asModel( self ):
        if self.info is None:
            raise ValueError(
                f"catalog record id={self.id!r} is missing info (info_id={self.info_id!r})",
            )
        if self.body is None:
            raise ValueError(
                f"catalog record id={self.id!r} is missing body (body_id={self.body_id!r})",
            )
        return Record(
            id   = self.id,
            info = self.info.asModel(),
            body = self.body.asModel(),
        )
