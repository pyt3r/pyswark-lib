from pathlib import Path
from typing import ClassVar

from pyswark.core import extractor
from pyswark.core import io
from pyswark.core.models import db
from pyswark.lib.pydantic import base

from pyswark.gluedb.models import iomodel

RecordNotFoundError = db.RecordNotFoundError


class Base( db.Db ):

    def _require( self, name ):
        record = self.get( name )
        if record is None:
            raise RecordNotFoundError( f"no record named {db._name( name )!r}" )
        return record

    def acquire( self, name ):
        return self._require( name ).to_model()

    def extract( self, name ):
        return self.acquire( name ).extract()


class Db( Base ):
    """
    GlueDb - A database of named records pointing to data sources.
    
    A GlueDb is a collection of named records, where each record can point to
    a data source via URI or contain inline data. Records can be extracted,
    loaded, and managed through a simple API.
    
    Key Features
    -----------
    - Store records by name with URI or inline data
    - Extract data from records automatically
    - Merge multiple databases together
    - Serialize to/from .db files
    
    Example
    -------
    >>> from pyswark.gluedb import db
    >>> 
    >>> # Create a new database
    >>> db = db.Db()
    >>> 
    >>> # Post records
    >>> db.post('file:./prices.csv', name='prices')
    >>> db.post({'uri': 'file:./config.json'}, name='config')
    >>> 
    >>> # Extract data
    >>> prices = db.extract('prices')
    >>> 
    >>> # List all names
    >>> print(db.names())  # [ 'prices', 'config' ]
    """
    IOMODEL: ClassVar = iomodel.IoModel
    allowed_models = ( IOMODEL, base.BaseModel )

    def _to_record( self, obj, name ):
        if isinstance( obj, base.BaseModel ):
            return super()._to_record( obj, name )

        parsed = str( obj ) if isinstance( obj, Path ) else obj
        if isinstance( parsed, str ):
            if io.can_read( parsed ):
                parsed = { 'uri': parsed }
            else:
                try:
                    parsed = io.parse( parsed )
                except ValueError:
                    pass

        if isinstance( parsed, dict ):
            name = parsed.get( 'name', name )
            obj  = self.IOMODEL( **{ k: v for k, v in parsed.items() if k != 'name' })
        elif isinstance( parsed, ( list, tuple )):
            obj = self.IOMODEL.fromArgs( *parsed )
        return super()._to_record( obj, name )

    def extract( self, name ):
        """
        Extract data from a record by name.
        
        This method retrieves the record and extracts its data. If the record
        points to a URI, the data will be loaded from that URI. If the record
        contains inline data, it will be returned directly.
        
        Parameters
        ----------
        name : str
            The name of the record to extract.
        
        Returns
        -------
        Any
            The extracted data (type depends on the record's data source).
        
        Example
        -------
        >>> db.post('file:./prices.csv', name='prices')
        >>> prices_df = db.extract('prices')
        """
        record = self._require( name )
        model  = self._handle( record, self.IOMODEL.extract )

        if extractor.is_extractor( model ):
            return model.extract()

        return model

    def load( self, data, name ):
        """Write *data* to the data source of record *name*.

        Raises ``TypeError`` when the record holds inline data.
        """
        model = self.acquire( name )
        if not isinstance( model, self.IOMODEL ):
            raise TypeError( f"record {db._name( name )!r} holds inline data; use put() to change it" )
        return model.load( data )

    def acquireExtract( self, name ):
        record = self._require( name )
        return self._handle( record, self.IOMODEL.acquireExtract )

    def acquireLoad( self, name ):
        record = self._require( name )
        return self._handle( record, self.IOMODEL.acquireLoad )

    def _handle( self, record, method, *args, **kwargs ):
        model = record.to_model()
        
        if isinstance( model, self.IOMODEL ):
            return method( model, *args, **kwargs )

        return model
