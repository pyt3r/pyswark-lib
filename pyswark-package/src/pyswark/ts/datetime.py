"""
Datetime Utilities
==================

This module provides datetime primitives for time series operations,
including timezone-aware datetime handling and datetime lists.

Classes
-------
Datetime
    A validated single datetime with timezone support.
DatetimeList
    A validated list of datetimes with efficient storage.
"""

import datetime
import re
from typing import Union, TypeVar

from dateutil import parser
import numpy as np
from pydantic import Field, field_validator, model_validator

from pyswark.core import _compat
from pyswark.core.models import converter, xputs
from pyswark.core.models.timezones import ABBREVIATIONS, get_timezone


NumpyArray = TypeVar( 'numpy.ndarray' )
DtypeType  = Union[ str, None ]
TznameType = Union[ str, None ]

# ISO 8601 without a timezone, so dateutil has nothing to add.
_NAIVE_ISO = re.compile(
    r'[0-9]{4}(?:-[0-9]{2}(?:-[0-9]{2}(?:[T ][0-9]{2}(?::[0-9]{2}(?::[0-9]{2}(?:\.[0-9]+)?)?)?)?)?)?'
)
# Full dates that ``datetime.fromisoformat`` reads the same way dateutil does.
_FULL_ISO = re.compile( r'[0-9]{4}-[0-9]{2}-[0-9]{2}(?:T[0-9]{2}(?::[0-9]{2}(?::[0-9]{2}(?:\.[0-9]+)?)?)?)?' )
_UNITS = frozenset( 'Y M W D h m s ms us ns ps fs as'.split() )


class Datetime( xputs.BaseInputs ):
    """
    A validated datetime with timezone support.

    Provides consistent datetime handling with timezone conversion
    and dtype specification.

    Parameters
    ----------
    data : str
        The datetime string.
    dtype : str, optional
        The numpy datetime64 resolution (e.g., 's', 'ms', 'D').
    tzname : str, optional
        The timezone name (e.g., 'UTC', 'US/Eastern').

    Example
    -------
    >>> dt = Datetime('2024-01-15T10:30:00', dtype='s', tzname='UTC')
    >>> dt_eastern = dt.astimezone('America/New_York')
    """
    data     : str
    dtype    : DtypeType = Field( default=None )
    tzname   : TznameType = Field( default=None )

    @classmethod
    def now( cls, tzname='UTC' ):
        now = datetime.datetime.now( datetime.timezone.utc ).replace( tzinfo=None )
        return cls( now, 's', 'UTC' ).astimezone( tzname )

    def to_numpy( self ):
        """Return the value as a ``numpy.datetime64``."""
        return self._data

    def to_datetime( self ) -> datetime.datetime:
        """Return the value as a naive ``datetime`` in this value's timezone."""
        text = str( self._data )
        if _FULL_ISO.fullmatch( text ):
            try:
                return datetime.datetime.fromisoformat( text )
            except ValueError:
                pass
        return parser.parse( text )

    dt       = _compat.property_alias( to_numpy, 'dt' )
    datetime = _compat.property_alias( to_datetime, 'datetime' )

    @field_validator( 'data', mode='before' ) 
    def before_data( cls, data ) -> str:
        return str( data ) if data is not None else data

    @field_validator( 'dtype', mode='before' ) 
    def before_dtype( cls, dtype ):
        return str( dtype ) if dtype is not None else dtype

    @model_validator( mode='after' ) 
    def after( self ):
        self.tzname = self.after_tzname( self.tzname, self.data )
        dtype       = self.after_dtype( self.dtype )
        data, dtype = self.after_data_dtype( self.data, dtype )

        self.data   = str( data )
        self._data  = data
        self.dtype  = str( dtype ) if dtype else dtype
        return self

    @classmethod
    def after_tzname( cls, tzname, data ):
        if _NAIVE_ISO.fullmatch( data ):
            return tzname or None

        try:
            _tzname = parser.parse( data, tzinfos=ABBREVIATIONS ).tzname()
        except:
            _tzname = None

        if tzname and _tzname and tzname != _tzname:
            raise ValueError( f"Mismatch between { tzname= } and { _tzname }" )

        return tzname or _tzname

    @staticmethod
    def after_dtype( dtype ):
        if dtype in _UNITS:
            dtype = np.dtype( f'datetime64[{dtype}]' )
        elif dtype:
            dtype = np.dtype( dtype )
        return dtype

    @classmethod
    def after_data_dtype( cls, data, dtype ):
        try:
            dt     = cls._np_datetime64( data )
            _dtype = dt.dtype
        except:
            dt     = parser.parse( data, tzinfos=ABBREVIATIONS )
            dt     = dt.combine( dt.date(), dt.time( )) # remove tzinfo
            dt     = cls._np_datetime64( str( dt ))
            _dtype = None

        if dtype and _dtype and _dtype < dtype:
            raise ValueError( f"{ data= } passed with mismatching { dtype= }" )

        dtype = dtype or _dtype
        dt = dt.astype( dtype ) if dtype else dt

        return ( dt, dtype )

    @staticmethod
    def _np_datetime64( data ):
        """ fix UTC with Z notation: 2025-01-08T12:30:00Z """
        if isinstance( data, str ) and 'Z' in data:
            data = data.replace( 'Z', '+00:00' )
            data = datetime.datetime.fromisoformat( data )
            data = data.astimezone( datetime.timezone.utc ).replace( tzinfo=None )

        return np.datetime64( data )

    def toDtype( self, dtype ):
        if self.after_dtype( self.dtype ) == self.after_dtype( dtype ):
            return self
        return Datetime( self.data, dtype, self.tzname )

    def astimezone( self, tzname: str ):
        """Return this instant in the timezone *tzname*.

        *tzname* is an IANA name such as ``America/New_York``, which follows
        daylight saving time, or an abbreviation such as ``EST``, which is a
        fixed offset. A value without a timezone is read as UTC.
        """
        if self.tzname == tzname:
            return self

        source = get_timezone( self.tzname or 'UTC' )
        target = get_timezone( tzname )
        aware  = self.to_datetime().replace( tzinfo=source )
        shift  = aware.astimezone( target ).utcoffset() - aware.utcoffset()
        moved  = self._data + np.timedelta64( int( shift.total_seconds() ), 's' )
        return Datetime( moved, moved.dtype, tzname )

    toTimezone = _compat.alias( astimezone, 'toTimezone' )


class Inputs( xputs.BaseInputs ):
    base    : Union[ NumpyArray, str, Datetime ]
    periods : Union[ NumpyArray, tuple[ int ], list[ int ] ] = Field( default_factory=lambda: [ 0])

    @field_validator( 'base', mode='before' ) 
    def _base( cls, base ):

        if isinstance( base, Datetime ):
            return base

        if isinstance( base, str ):
            return Datetime( base )

        if isinstance( base, dict ):
            return Datetime( **base )

        return base

    @model_validator( mode='after' ) 
    def after( self ):

        base = self.base
        periods = self.periods

        if isinstance( base, Datetime ) and isinstance( periods, list ):
            _check_sorted( np.asarray( periods, dtype=np.int64 ))

        else:
            base, periods = self._after( base, periods )
            self.base = base
            self.periods = periods

        return self

    def _after( self, base, periods ):

        if isinstance( base, ( list, tuple, np.ndarray )):
            base, periods = _parse_values( base )

        base = base if isinstance( base, Datetime ) else Datetime( base )
        periods = np.asarray( periods )

        if np.issubdtype( periods.dtype, np.timedelta64 ):
            periods = ( base.to_numpy() + periods ).astype( base.dtype )

        if np.issubdtype( periods.dtype, np.datetime64 ):
            # Offsets count in the base unit, so both sides must share it.
            unit = np.result_type( base.to_numpy().dtype, periods.dtype )
            if unit != base.to_numpy().dtype:
                base = Datetime( base.to_numpy().astype( unit ), unit, base.tzname )
            periods = ( periods.astype( unit ) - base.to_numpy() )

        valid = np.issubdtype( periods.dtype, int ) or np.issubdtype( periods.dtype, np.timedelta64 )
        if not valid:
            raise TypeError( f"{ periods.dtype= } must be int or timedelta " )

        periods = periods.astype( int )
        _check_sorted( periods )

        return base, periods.tolist()


def _check_sorted( periods ):
    if ( periods[ 1: ] < periods[ :-1 ]).any():
        raise ValueError( "periods must be sorted" )


def _parse_value( value ):
    """Return the ``datetime64`` that ``Datetime( value )`` would hold."""
    if isinstance( value, np.datetime64 ):
        return Datetime( value ).to_numpy() if np.isnat( value ) else value
    if type( value ) is datetime.datetime and value.tzinfo is None:
        return np.datetime64( value, 'us' if value.microsecond else 's' )
    try:
        return Datetime.after_data_dtype( Datetime.before_data( value ), None )[ 0 ]
    except Exception:
        return Datetime( value ).to_numpy()  # raise the usual validation error


def _parse_values( values ):
    """Return the base ``Datetime`` and every value as one ``datetime64`` array."""
    base = Datetime( Datetime( values[ 0 ]).to_numpy() )

    if isinstance( values, np.ndarray ) and values.ndim == 1 and values.dtype.kind == 'M':
        if np.isnat( values ).any():
            raise ValueError( "datetimes must not contain NaT" )
        array = values.astype( base.to_numpy().dtype )
        return base, array

    parsed = [ base.to_numpy() ]
    parsed.extend( _parse_value( value ) for value in values[ 1: ])
    unit = np.result_type( *{ value.dtype for value in parsed })
    array = np.array( parsed, dtype=unit )
    if np.isnat( array ).any():
        raise ValueError( "datetimes must not contain NaT" )
    if unit != base.to_numpy().dtype:
        base = Datetime( array[ 0 ], unit, base.tzname )
    return base, array


class DatetimeList( converter.ConverterModel ):
    """
    A validated list of datetimes.

    Efficiently stores a list of datetimes as a base datetime plus
    deltas, enabling compact serialization.

    Parameters
    ----------
    inputs : Inputs or array-like
        The datetime data.

    Attributes
    ----------
    to_numpy()
        The datetime array (dtype datetime64).
    basedt : numpy.datetime64
        The base datetime.
    deltas : numpy.ndarray
        The delta offsets from base.

    Example
    -------
    >>> from pyswark.ts.datetime import DatetimeList
    >>> dates = DatetimeList([ '2024-01-01', '2024-01-02', '2024-01-03' ])
    >>> print(len(dates))  # 3
    >>> print(dates.to_numpy())
    """
    inputs : Inputs

    def __len__( self ):
        return len( self.to_numpy() )

    def to_numpy( self ):
        """Return the values as a ``datetime64`` array."""
        return self.outputs[ 'dt' ]

    dt = _compat.property_alias( to_numpy, 'dt' )

    @property
    def basedt( self ):
        """Return the base datetime."""
        return self.outputs[ 'basedt' ]

    @property
    def deltas( self ):
        """Return the delta offsets."""
        return self.outputs[ 'deltas' ]

    @property
    def dtype( self ):
        """Return the datetime dtype."""
        return self.inputs.base.dtype

    def astype( self, dtype ):
        base = self.inputs.base
        to   = base.after_dtype( dtype )
        new  = self.to_numpy().astype( to )
        return DatetimeList( new )

    def resample( self, to ):
        """ return sampled Datetimelist """

        base = self.inputs.base
        curr = base.after_dtype( base.dtype )
        to   = base.after_dtype( to )
        if not to:
            raise ValueError( f"invalid sampling size: { to= }" )

        new = self.to_numpy()
        if to < curr: # downsample
            new = new.astype( to ) + 1

        elif to > curr: # upsample
            oldRes = new + 1
            newRes = new.astype( to )
            offset = ( newRes - newRes ) + 1
            new    = oldRes - offset

        return DatetimeList( new )

    @staticmethod
    def convert( inputs: Inputs ) -> dict[ str, Union[ Datetime, np.ndarray ] ]:
        results = { 
            'basedt' : inputs.base.to_numpy(),
            'deltas' : np.asarray( inputs.periods ), }
        return { 
            'dt' : results[ 'basedt' ] + results[ 'deltas' ],
            **results, }
