import functools

from pyswark.core.fsspec import fix


def path( func ):

    @functools.wraps( func )
    def wrapper( self, path, *args, **kwargs ):

        handler = fix.getHandler( None, self.protocol, self.target_username )

        if handler:
            root = handler.getPath()
            if path and not path.startswith( str( root )):
                path = str( root / str( path ).lstrip( '/' ))

        return func( self, path, *args, **kwargs )

    return wrapper


class Base:
    protocol = None

    def __init__( self, *args, **kwargs ):
        super().__init__( *args, **kwargs )
        self.target_username = kwargs.get( 'target_username', None )

    @path
    def open( self, path, *args, **kw ):
        return super().open( path, *args, **kw )
