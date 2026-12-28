import pydrive2.fs

from pyswark.core.fsspec._base import Base


class GDriveFileSystem( Base, pydrive2.fs.GDriveFileSystem ):
    """GDrive filesystem registered under the ``gdrive2`` protocol.

    When used via ``fsspec.filesystem('gdrive2', target_username=...)``,
    the ``root`` attribute is set from the sekret's ``path``. This
    override makes relative paths passed to ``fs.open(...)`` behave
    like ``gdrive2://@user/<root-relative-path>``.
    """
    protocol = 'gdrive2'
