import os
import pathlib

from pyswark.lib.aenum import AliasEnum, Alias

import pyswark


class Mixin:

    @property
    def uri( self ):
        uri = self.value
        if isinstance( uri, tuple ):
            uri = uri[ 1 ]
        if isinstance( uri, pathlib.Path ):
            uri = uri.as_posix()
        return uri


class Base( Mixin, AliasEnum ):
    pass


def sekrets_root() -> pathlib.Path:
    """
    Directory containing ``*.pjson`` sekrets hubs (e.g. ``gdrive2.pjson``).

    Static, read-mostly catalogs use ``.pjson`` so they load cleanly on
    read-only Docker mounts (no SQLite WAL/journal sidecars).

  * ``PYSWARK_SEKRETS_ROOT`` — explicit root (prod-slim mounts host ``sekrets/`` at ``/sekrets``).
  * Otherwise ``<workspace>/sekrets`` when ``pyswark`` is imported from a source tree, or
    ``<site-packages>/../sekrets`` when installed as a wheel (usually missing; set the env var).
    """
    env_root = os.environ.get( "PYSWARK_SEKRETS_ROOT", "" ).strip()
    if env_root:
        return pathlib.Path( env_root ).expanduser().resolve()
    root     = pathlib.Path( pyswark.__file__ ).parent
    project  = ( root / ".." / ".." ).resolve()
    return ( project / "sekrets" ).resolve()


class Settings( Base ):
    _SEKRETS = sekrets_root()

    GITHUB_IO_DEMO = './github-io-demo.pjson', Alias( 'github-io-demo' )
    GDRIVE2        = _SEKRETS / 'gdrive2.pjson', Alias( 'gdrive2' )
