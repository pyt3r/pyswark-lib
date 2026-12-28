from pathlib import Path

from sqlalchemy import text

from pyswark.lib.locate import locate

from pyswark.core.io import base
from pyswark.core.models import db as core_db


_META_TABLE = "_pyswark_catalog_meta"


def set_catalog_meta( catalog: core_db.Db, model_uri: str ) -> None:
    """Persist the catalog model URI so reads reopen the correct subclass."""
    engine = catalog._getSqlModel().engine
    with engine.connect() as conn:
        conn.execute( text( f"""
            CREATE TABLE IF NOT EXISTS {_META_TABLE} (
                id INTEGER PRIMARY KEY,
                model_uri TEXT NOT NULL
            )
        """ ))
        conn.execute( text( f"DELETE FROM {_META_TABLE}" ))
        conn.execute(
            text( f"INSERT INTO {_META_TABLE} (id, model_uri) VALUES (1, :uri)" ),
            { "uri": model_uri },
        )
        conn.commit()


def resolve_catalog_class( path: Path ) -> type[ core_db.Db ]:
    """Return the GlueDb subclass stored in *path*, defaulting to ``gluedb.db.Db``."""
    from pyswark.gluedb import db as gluedb_db

    if not path.exists():
        return gluedb_db.Db

    import sqlite3

    try:
        conn = sqlite3.connect( path )
        try:
            row = conn.execute(
                f"SELECT model_uri FROM {_META_TABLE} WHERE id=1"
            ).fetchone()
        except sqlite3.OperationalError:
            row = None
        finally:
            conn.close()
        if row and row[ 0 ]:
            try:
                cls = locate( row[ 0 ] )
            except LookupError:
                cls = None
            if isinstance( cls, type ) and issubclass( cls, core_db.Db ):
                return cls
    except sqlite3.Error:
        pass

    return gluedb_db.Db


class DbCatalog( base.AbstractDataHandler ):
    """Read/write GlueDb catalogs stored as SQLite ``.db`` files."""

    def read( self, **kwargs ):
        return self._openCatalog()

    def write( self, data, overwrite=False, **kwargs ):
        if not overwrite and self.exists():
            raise base.CannotOverwrite( self.uri.inputs.uri )
        if overwrite and self.exists():
            self.rm()
        self._writeCatalog( data )

    def _read( self, fp, **kwargs ):
        return self._openCatalog()

    def _write( self, data, fp, **kwargs ):
        self._writeCatalog( data )

    def _catalog_path( self ) -> Path:
        uri = self.uri.inputs.uri
        if uri.startswith(( "pyswark:", "pyswark://" )):
            from pyswark.core.fsspec.fix import Pyswark

            return Path( Pyswark( uri ).getPath() )
        return Path( self.path )

    def _openCatalog( self ):
        path = self._catalog_path()
        catalog_cls = resolve_catalog_class( path )
        return catalog_cls.openCatalog( path )

    def _writeCatalog( self, data ):
        if not isinstance( data, core_db.Db ):
            raise TypeError( f"DbCatalog.write expects Db, got {type( data )}" )

        path = self._catalog_path().resolve()
        if (
            data.catalogPath is not None
            and Path( data.catalogPath ).resolve() == path
            and path.exists()
        ):
            set_catalog_meta( data, type( data ).getModelUri() )
            return

        catalog = type( data ).openCatalog( path )
        try:
            for rec in data.records:
                catalog.put( rec, name=rec.info.name )
            set_catalog_meta( catalog, type( data ).getModelUri() )
        finally:
            catalog.dispose()
