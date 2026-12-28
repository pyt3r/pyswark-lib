from pathlib import Path


class Ext:

    def __init__( self, name ):
        # Normalize so ``.split`` / ``.rstrip`` work; accepts :class:`pathlib.Path` or str.
        self._name = '' if name is None else str( name )

    @property
    def name( self ):
        """First dot-separated segment of the basename (e.g. ``file.csv.gz`` -> ``file``).

        Uses only the final path component, so ``/path/to/dir.gluedbc/`` -> ``dir``.
        """
        base = Path( self._name.rstrip( '/' )).name
        if not base:
            return ''
        first, *_ = base.split( '.' )
        return first

    @property
    def full( self ):
        """ i.e. file.csv.gz -> csv.gz """
        if not self._name:
            return ''

        name, *parts = self._name.split( '.' )
        return '.'.join( list( parts ))

    @property
    def root( self ):
        """ i.e. file.csv.gz -> csv """
        if not self.full:
            return ''

        *parts, absolute = self.full.split( '.' )
        return '.'.join( list( parts )[ :1 ])

    @property
    def absolute( self ):
        """ i.e. file.csv.gz -> gz """
        if not self.full:
            return ''

        *parts, absolute = self.full.split( '.' )
        return absolute
