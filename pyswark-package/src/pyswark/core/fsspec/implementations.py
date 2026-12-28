from fsspec.implementations.local import LocalFileSystem

from pyswark.core.fsspec._base import Base


class PyswarkFileSystem( Base, LocalFileSystem ):
    """Local filesystem rooted at the pyswark package directory.

    Paths are resolved relative to the installed ``pyswark`` package,
    e.g. ``data/df.csv`` → ``<pyswark_root>/data/df.csv``.
    """
    protocol = 'pyswark'
