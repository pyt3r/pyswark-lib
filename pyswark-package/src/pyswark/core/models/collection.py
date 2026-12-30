"""Collections that keep the type of every element when serialized."""

import math
from typing import Any, Union

from pydantic import field_validator

from pyswark.core import _compat
from pyswark.core.models import primitive
from pyswark.lib.pydantic import base, ser_des


class Interface( primitive.Interface ):

    def asDict( self ):
        raise NotImplementedError


class Base( Interface ):
    inputs: Any

    def __init__( self, inputs ):
        return super().__init__( inputs=inputs )

    @field_validator( 'inputs' )
    def _inputs( cls, inputs ) -> list:
        new = []
        for i, element in enumerate( inputs ):
            if isinstance( element, base.BaseModel ):
                element = element.toDict()
            elif ser_des.isSerializedDict( element ):
                pass
            elif ( klass := TYPES.get( type( element )) or primitive.TYPES.get( type( element ))):
                element = klass( element ).toDict()
            else:
                raise ValueError( f"Cannot handle {type(element)} for data[ {i} ]" )
            new.append( element )
        return new

    def extractModels( self ):
        return [ ser_des.fromDict( e ) for e in self.inputs ]

    def extract( self ):
        return [ _value( model ) for model in self.extractModels() ]

    def asCollection( self ):
        return self


def _value( model ):
    if isinstance( model, ( Base, primitive.Base )):
        return model.extract()
    return model


class List( Base ):
    inputs: Union[ list, tuple ]

    def asDict( self ):
        """Return a ``Dict`` from key-value pairs, or else keyed by position."""
        extracted = list( self.extract() )
        if all( isinstance( item, ( tuple, list )) and len( item ) == 2 for item in extracted ):
            return Dict( extracted )
        return Dict( dict( enumerate( extracted )))


class Tuple( List ):

    def extract( self ):
        return tuple( super().extract( ))


class Set( List ):

    def __init__( self, inputs ):
        if isinstance( inputs, set ):
            inputs = list( inputs )
        return super().__init__( inputs=inputs )

    def extract( self ):
        return set( super().extract( ))

    def signature( self ) -> str:
        """Hash of the members, independent of their stored order."""
        return primitive._signature( self.extract() )


class Dict( List ):
    """A mapping built from a ``dict`` or from ``(key, value)`` pairs."""

    inputs: Union[ dict, list ]

    @field_validator( 'inputs' )
    def _inputs( cls, inputs ) -> list:
        if isinstance( inputs, dict ):
            inputs = list( inputs.items() )
        elif inputs and all( ser_des.isSerializedDict( entry ) for entry in inputs ):
            return _encode_pairs( inputs, strict=False )[ 0 ]  # the saved form
        else:
            for i, entry in enumerate( inputs ):
                if not isinstance( entry, ( tuple, list )) or len( entry ) != 2:
                    raise ValueError( f"inputs[ {i} ] must be a (key, value) pair, got {entry!r}" )
        return _encode_pairs( inputs, strict=True )[ 0 ]

    def extract( self ):
        return dict( super().extract() )

    def asDict( self ):
        return self

    def signature( self ) -> str:
        """Hash of key/value pairs with keys sorted for stability."""
        return primitive._signature( self.extract() )

    getSignature = _compat.alias( signature, 'getSignature' )


TYPES = {
    list  : List,
    tuple : Tuple,
    set   : Set,
    dict  : Dict,
}


class Infer( primitive.Infer ):
    """Deprecated. Use :func:`pyswark.core.models.wrap`."""

    TYPE_MAP = TYPES


_URIS = { klass: klass.getUri() for klass in ( *primitive.TYPES.values(), *TYPES.values()) }
_KINDS = { _URIS[ klass ]: kind for kind, klass in ( *primitive.TYPES.items(), *TYPES.items()) }


def _envelope( klass, inputs ):
    return { 'model': _URIS[ klass ], 'contents': { 'inputs': inputs }}


def _is_plain( value, kind ):
    return type( value ) is kind and ( kind is not float or math.isfinite( value ))


def _encode_pairs( pairs, strict ):
    """Return the envelopes and the plain dict for *pairs* in one pass."""
    encoded, values = [], {}
    for i, pair in enumerate( pairs ):
        if strict:
            key, value = _encode( pair[ 0 ], i ), _encode( pair[ 1 ], i )
            entries = [( _envelope( Tuple, [ key[ 0 ], value[ 0 ]]), key[ 1 ], value[ 1 ])]
        else:
            entries = _legacy_entries( pair, i )
        for envelope, key, value in entries:
            try:
                duplicate = key in values
            except TypeError:
                raise ValueError( f"inputs[ {i} ] has an unhashable key {key!r}" ) from None
            if duplicate:
                raise ValueError( f"inputs[ {i} ] must be unique, got duplicate={key}" )
            values[ key ] = value
            encoded.append( envelope )
    return encoded, values


def _encode( element, index=0 ):
    """Return ``(envelope, plain value)`` for one element."""
    kind = type( element )
    if kind in primitive.TYPES:
        if _is_plain( element, kind ):
            return _envelope( primitive.TYPES[ kind ], element ), element
        return _normalize( primitive.TYPES[ kind ]( element ).toDict() )
    if kind is list or kind is tuple:
        return _sequence( kind, [ _encode( e, i ) for i, e in enumerate( element )])
    if kind is dict:
        if ser_des.isSerializedDict( element ):
            return _normalize( element )
        encoded, values = _encode_pairs( element.items(), True )
        return _envelope( Dict, encoded ), values
    if kind is set:
        return _normalize( Set( element ).toDict() )
    if isinstance( element, base.BaseModel ):
        return _normalize( element.toDict() )
    raise ValueError( f"Cannot handle {kind} for data[ {index} ]" )


def _sequence( kind, children ):
    encoded = _envelope( TYPES[ kind ], [ child for child, _ in children ])
    return encoded, kind( value for _, value in children )


def _normalize( envelope ):
    """Decode an envelope and return its canonical form with the plain value."""
    uri = envelope.get( 'model' )
    contents = envelope.get( 'contents' )
    kind = _KINDS.get( uri ) if isinstance( uri, str ) else None
    if kind is not None and isinstance( contents, dict ) and contents.keys() == { 'inputs' }:
        inputs = contents[ 'inputs' ]
        if kind in primitive.TYPES:
            if _is_plain( inputs, kind ):
                return _envelope( primitive.TYPES[ kind ], inputs ), inputs
        elif isinstance( inputs, list ) and all( ser_des.isSerializedDict( c ) for c in inputs ):
            if kind is dict:
                encoded, values = _encode_pairs( inputs, False )
                return _envelope( Dict, encoded ), values
            if kind is not set:
                return _sequence( kind, [ _normalize( child ) for child in inputs ])

    try:
        value = _value( ser_des.fromDict( envelope ))
    except TypeError as exc:
        raise ValueError( str( exc )) from exc
    return Base._inputs([ value ])[ 0 ], value


def _legacy_entries( envelope, index ):
    """Read one saved entry, including the looser forms older versions wrote."""
    encoded, entry = _normalize( envelope )
    if isinstance( entry, tuple ) and len( entry ) == 2:
        return [( encoded, *entry )]

    if isinstance( entry, dict ):
        pairs = list( entry.items() )
    elif isinstance( entry, ( list, tuple, set )) and len( entry ) >= 2:
        key, *rest = entry
        kind = tuple if isinstance( entry, set ) else type( entry )
        pairs = [( key, rest[ 0 ] if len( rest ) == 1 else kind( rest ))]
    else:
        raise ValueError( f"inputs[ {index} ] must be a (key, value) pair, got {entry!r}" )
    return [( _encode(( key, value ))[ 0 ], key, value ) for key, value in pairs ]
