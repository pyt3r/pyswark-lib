import sys
from functools import lru_cache
from types import ModuleType

from pyswark.lib.locate import locate


@lru_cache( maxsize=4096 )
def _resolve( path ):
    """Locate ``path`` once and remember which module holds it."""
    target = path
    if target.startswith( 'python:' ):
        target = target[ len( 'python:' ): ].lstrip( '/' )
    try:
        obj = locate( target )
    except LookupError as exc:
        raise FileNotFoundError( target ) from exc

    parts = target.split( '.' )
    for split in range( len( parts ), 0, -1 ):
        module_name = '.'.join( parts[ :split ])
        module = sys.modules.get( module_name )
        if isinstance( module, ModuleType ):
            attrs = tuple( parts[ split: ])
            if _walk( module, attrs ) is obj:
                return module_name, attrs, obj
    return None, (), obj


def _walk( obj, attrs ):
    for attr in attrs:
        obj = getattr( obj, attr, None )
    return obj


def _locate_cached( path ):
    module_name, attrs, obj = _resolve( path )
    if module_name is None:
        return obj
    # Re-read the attribute so a reloaded module yields its new class.
    module = sys.modules.get( module_name )
    current = _walk( module, attrs ) if module is not None else None
    if current is None:
        _resolve.cache_clear()
        return _resolve( path )[ 2 ]
    return current


class TypeCheck:

    @classmethod
    def checkIfAllowedType( cls, base, allowed=None ):
        base = cls.importType( base )
        allowed = allowed or []
        allowed = allowed if isinstance( allowed, list ) else [ allowed ]
        match = [ cls.isSameType( base, a ) for a in allowed ]
        if allowed and not any( match ):
            raise ValueError( f"type={ base } is not an allowed type: {allowed=}" )

    @classmethod
    def checkIfAllowedSubType( cls, base, allowed=None ):
        base = cls.importType( base )
        allowed = allowed or []
        allowed = allowed if isinstance( allowed, list ) else [ allowed ]
        match = [ cls.isSubclass( base, a ) for a in allowed ]
        if allowed and not any( match ):
            raise ValueError( f"type={ base } is not an allowed subclass: {allowed=}" )

    @classmethod
    def checkIfAllowedInstance( cls, obj, allowed=None ):
        allowed = allowed or []
        allowed = allowed if isinstance( allowed, list ) else [ allowed ]
        match = [ cls.isInstance( obj, a ) for a in allowed ]
        if allowed and not any( match ):
            raise ValueError( f"object={ obj } is not an allowed instance: {allowed=}" )

    @classmethod
    def isSameType( cls, one, other ):
        one   = cls.importType( one )
        other = cls.importType( other )
        return one == other

    @classmethod
    def checkIfSubclass( cls, one, other ):
        if not cls.isSubclass( one, other ):
            raise ValueError( f"type={ one } is not a subclass of { other }" )

    @classmethod
    def isSubclass( cls, one, other ):
        one   = cls.importType( one )
        other = cls.importType( other )
        return issubclass( one, other )

    @classmethod
    def checkIfInstance( cls, obj, klass ):
        if not cls.isInstance( obj, klass ):
            raise ValueError( f"object={ obj } is not an instance of { klass }" )

    @classmethod
    def isInstance( cls, obj, klass ):
        klass = cls.importType( klass )
        return isinstance( obj, klass )

    @staticmethod
    def importType( klass ):
        if isinstance( klass, str ):
            return _locate_cached( klass )
        klass = klass if isinstance( klass, type ) else type( klass )
        return klass

