from __future__ import annotations

import enum as _enum
import threading
from functools import singledispatchmethod
from pathlib import Path
from typing import ClassVar

from pydantic import Field, PrivateAttr, field_validator, model_validator
from sqlalchemy import and_, func, or_, text
from sqlalchemy.orm import selectinload
from sqlmodel import SQLModel, create_engine, Session, select

from pyswark.lib import enum
from pyswark.lib.pydantic import base

from pyswark.core.models import mixin, record, body, info
from pyswark.core.models.record_filter import CatalogRecordFilter, build_record_filter_clauses


class MixinName:

    @staticmethod
    def _processName( name ):
        if isinstance( name, _enum.Enum ):
            name = name.name
        return name


class MixinDb( base.BaseModel, MixinName ):
    """Base class for a database backed by SQLite (in-memory or file)."""
    AllowedTypes     : ClassVar[ list[ str | type ] ] = []
    AllowedInstances : ClassVar[ list[ str | type ] ] = []

    catalogPath : Path | None           = Field( default=None, description="Path to persistent .db SQLite catalog" )
    url         : str                   = Field( default='', description="Legacy URI field; prefer catalogPath" )
    datahandler : str                   = Field( default='pjson', description="Legacy datahandler (unused for .db catalogs)" )
    engine_url  : str                   = Field( default='', description="SQLModel engine URL override" )
    persist     : bool                  = Field( default=False, description="Deprecated; file-backed catalogs persist inline" )

    seedRecords  : list[ record.Record ] | None = Field( default=None, exclude=True, repr=False )

    _sqlModel    : DbSQLModel | None      = PrivateAttr( default=None )

    @field_validator( 'catalogPath', mode='before' )
    @classmethod
    def _catalogPath( cls, v ):
        if v is None or v == '':
            return None
        return Path( v ) if not isinstance( v, Path ) else v

    @field_validator( 'url', mode='before' )
    @classmethod
    def _url( cls, v ):
        if isinstance( v, Path ):
            v = str( v )
        return v

    @model_validator( mode='before' )
    @classmethod
    def _captureSeedRecords( cls, data ):
        if isinstance( data, dict ) and data.get( 'records' ):
            data = dict( data )
            data[ 'seedRecords' ] = data.pop( 'records' )
        return data

    @field_validator( 'seedRecords', mode='before' )
    @classmethod
    def _seedRecords_before( cls, value ):
        if not value:
            return value
        from pyswark.lib.pydantic import ser_des

        out = []
        for item in value:
            if isinstance( item, record.Record ):
                out.append( item )
            elif isinstance( item, dict ):
                if ser_des.isSerializedDict( item ):
                    out.append( ser_des.fromDict( item ))
                else:
                    out.append( record.Record.model_validate( item ))
            else:
                out.append( item )
        return out

    @model_validator( mode='after' )
    def _seedFromRecords( self ):
        if self.seedRecords:
            for rec in list( self.seedRecords ):
                self._getSqlModel().post( rec, name=rec.info.name )
            object.__setattr__( self, 'seedRecords', None )
        return self

    @property
    def records( self ) -> list[ record.Record ]:
        """All records in the catalog (queried from SQLite)."""
        if self._sqlModel is None and self.catalogPath is None and not self.seedRecords:
            return []
        return self.getAll()

    def model_dump( self, *args, **kwargs ):
        """Include catalog rows when serializing in-memory Db instances."""
        data = super().model_dump( *args, **kwargs )
        if self.catalogPath is None:
            rows = self.getAll()
            if rows:
                from pyswark.lib.pydantic import ser_des

                data[ 'records' ] = [ ser_des.toDict( rec ) for rec in rows ]
        return data

    @classmethod
    def openCatalog( cls, path: Path | str, **kw ):
        """
        Open or create a file-backed SQLite catalog at *path*.

        Parameters
        ----------
        path
            Filesystem path to a ``.db`` SQLite catalog file.
        **kw
            Forwarded to the catalog constructor.

        Returns
        -------
        Db
            Catalog instance with lazy persistent ``DbSQLModel`` backing.
        """
        catalog_path = Path( path )
        create = not catalog_path.exists()
        if create:
            catalog_path.parent.mkdir( parents=True, exist_ok=True )
        inst = cls( catalogPath=catalog_path, **kw )
        if create:
            inst._getSqlModel()
        return inst

    @classmethod
    def connect( cls, url, datahandler='', persist=False, **kw ):
        """
        Open a catalog from a filesystem path or ``file:`` URI.

        Deprecated parameters ``datahandler`` and ``persist`` are accepted
        for call-site compatibility but ignored for ``.db`` catalogs.
        """
        _ = datahandler, persist
        if isinstance( url, Path ):
            return cls.openCatalog( url, **kw )
        raw = str( url )
        if raw.startswith( 'file:' ):
            raw = raw[ 5: ]
        if raw.startswith( 'sqlite:' ):
            return cls( engine_url=raw, **kw )
        return cls.openCatalog( raw, **kw )

    def __enter__( self ):
        return self

    def __exit__( self, exc_type, exc_val, exc_tb ):
        if exc_type is None:
            self.persistToFile()
        self.dispose()
        return False

    def persistToFile( self ):
        """No-op for file-backed catalogs (mutations commit via SQLite)."""

    def dispose( self ):
        """Release the SQLite engine and connection pool."""
        if self._sqlModel is not None:
            self._sqlModel.dispose()
            self._sqlModel = None

    def _engineUrl( self ) -> str:
        if self.engine_url:
            return self.engine_url
        if self.catalogPath is not None:
            return f"sqlite:///{self.catalogPath.resolve()}"
        return 'sqlite:///:memory:'

    def _getSqlModel( self ) -> 'DbSQLModel':
        if self._sqlModel is None:
            self._sqlModel = DbSQLModel( self._engineUrl(), dbType=type( self ))
        return self._sqlModel

    @classmethod
    def _post( cls, obj, name=None, **infoKw ):
        try:
            return super()._post( obj, name=name, **infoKw )
        except NotImplementedError:
            obj, name = cls._post_fallback( obj, name=name, **infoKw )
            return super()._post( obj, name=name, **infoKw )

    @property
    def enum( self ):
        return enum.Enum.createDynamically({ n: n for n in self.getNames() })

    def getNames( self ):
        return [ rec.info.name for rec in self.getAll() ]

    def getNameList( self, group: str | None = None ) -> list[ str ]:
        """
        Return record names, optionally filtered by group prefix.

        Metadata-only SQL query (no body load). When *group* is set, matches
        records whose ``info.name`` equals ``group`` or starts with ``f"{group}-"``;
        results are ordered by name.
        """
        return self._getSqlModel().getNameList( group )

    def latestNameInGroup( self, group: str ) -> str | None:
        """
        Return the newest record name in *group* by ``info.date_created``.

        Metadata-only SQL query. Group membership uses the same prefix rule as
        :meth:`getNameList`. Ties on ``date_created`` are broken by record id
        (insertion order); returns ``None`` when no records match.
        """
        return self._getSqlModel().latestNameInGroup( group )

    def getAll( self ):
        return self._getSqlModel().getAll()

    def listRecords(
        self,
        *,
        filters  : CatalogRecordFilter | None = None,
        sort_key : str                      = "name",
        sort_dir : str                      = "asc",
        offset   : int                      = 0,
        limit    : int | None               = None,
    ) -> tuple[ list[ record.Record ], int ]:
        """
        Query catalog records with optional SQL filters, sort, and pagination.

        Returns ``(records, filtered_total)`` where *filtered_total* is the row
        count before the ``[offset:offset+limit]`` window is applied.
        """
        return self._getSqlModel().listRecords(
            filters  = filters,
            sort_key = sort_key,
            sort_dir = sort_dir,
            offset   = offset,
            limit    = limit,
        )

    def postAll( self, objs ):
        sql = self._getSqlModel()
        for obj in objs:
            if isinstance( obj, record.Record ):
                sql.post( obj, name=obj.info.name )
            else:
                sql.post( obj )
        return self

    def post( self, obj, name=None, **infoKw ):
        name = self._processName( name )
        return self._getSqlModel().post( obj, name=name, **infoKw )

    def getByName( self, name ):
        name = self._processName( name )
        return self._getSqlModel().getByName( name )

    def deleteByName( self, name ):
        name = self._processName( name )
        return self._getSqlModel().deleteByName( name )

    def put( self, obj, name=None ):
        return self._getSqlModel().put( obj, name=name )

    def __contains__( self, name ):
        name = self._processName( name )
        return name in self._getSqlModel()

    def asSQLModel( self, url=None, **kw ):
        if url is None:
            return self._getSqlModel()
        db_model = DbSQLModel( url, **kw, dbType=type( self ))
        db_model.postAll( self.getAll() )
        return db_model

    def materializeInMemory( self ):
        """Return an in-memory copy with embedded records (no ``catalogPath``).

        Use this to export a file-backed catalog as ``.pjson``: the result
        serializes its records inline via :meth:`model_dump`, which is the form
        :class:`pyswark.core.io.json.Pjson` expects when reading back into a
        ``seedRecords`` list.
        """
        copy = type( self )()
        for rec in self.getAll():
            copy.put( rec, name=rec.info.name )
        return copy


class MixinPost( mixin.TypeCheck ):

    @classmethod
    def _post_fallback( cls, obj, name=None, **infoKw ):
        cls._raise( obj, name, **infoKw )

    @classmethod
    def _raise( cls, obj, name, **infoKw ):
        raise NotImplementedError( f"post() not implemented for type { type(obj) } (name='{ name })'" )

    @singledispatchmethod
    @classmethod
    def _post( cls, obj, name=None, **infoKw ):
        """Post an object to the database. Dispatches based on type."""
        cls._raise( obj, name )

    @_post.register( record.Record )
    @classmethod
    def _post_record( cls, rec: record.Record, name=None, **infoKw ):
        """Post a Record directly."""
        if name:
            infoKw[ 'name' ] = name

        if infoKw:
            rec.info = rec.info.clone( **infoKw )

        return cls._post_after( rec )

    @_post.register( body.Body )
    @classmethod
    def _post_body( cls, bod: body.Body, name=None, **infoKw ):
        """Post a Body directly."""
        if name is None:
            raise ValueError( f"name is required for type={ type(bod) }" )
        infoKw[ 'name' ] = name
        rec = record.Record( info=infoKw, body=bod )
        return cls._post_after( rec )

    @_post.register( base.BaseModel )
    @classmethod
    def _post_model( cls, model: base.BaseModel, name=None, **infoKw ):
        """Post a BaseModel (wraps in a Record)."""
        if not name:
            raise ValueError( f"name is required for type={ type(model) }" )
        infoKw[ 'name' ] = name
        rec = record.Record( info=infoKw, body={ 'model': model })
        return cls._post_after( rec )

    @classmethod
    def _post_after( cls, rec: record.Record ):
        """Validate the record and return it."""
        cls.checkIfInstance( rec, record.Record )
        cls._checkModel( rec.body.model )
        return rec

    @classmethod
    def _checkModel( cls, model ):
        cls.checkIfAllowedType( model, cls.AllowedTypes )
        cls.checkIfAllowedSubType( model, cls.AllowedInstances )


class Db( MixinDb, MixinPost ):
    AllowedTypes     : ClassVar[ list[ str | type ] ] = []
    AllowedInstances : ClassVar[ list[ str | type ] ] = []


class MixinConnect:
    """Mixin providing context manager functionality for database connections."""

    @classmethod
    def connect( cls, url='sqlite:///:memory:', dbType=Db, **kw ):
        """
        Connect to a database and return a context manager.

        Parameters
        ----------
        url : str, optional
            Database URL. Defaults to in-memory SQLite.
        dbType : type, optional
            The Db class to use. Defaults to Db.
        **kw
            Additional arguments passed to create_engine().

        Returns
        -------
        DbSQLModel
            A DbSQLModel instance that can be used as a context manager.
        """
        instance = cls( url=url, dbType=dbType, **kw )
        return instance

    def __init__( self, *args, **kwargs ):
        """Initialize context manager state."""
        super().__init__( *args, **kwargs )
        self._session = None
        self._in_context = False

    def __enter__( self ):
        """Enter context manager - create and store session."""
        if self._session is not None:
            raise RuntimeError( "Already in a context manager" )
        self._session = Session( self.engine )
        self._in_context = True
        return self

    def __exit__( self, exc_type, exc_val, exc_tb ):
        """Exit context manager - commit or rollback, then close session."""
        if self._session is None:
            return False

        try:
            if exc_type is None:
                self._session.commit()
            else:
                self._session.rollback()
        finally:
            self._session.close()
            self._session = None
            self._in_context = False
            self.dispose()

        return False

    def _get_session( self ):
        """Get the current session, returning None if not in context manager."""
        if self._in_context and self._session is not None:
            return self._session
        return None

    def dispose( self ):
        """Release the engine and its connection pool. No-op in base; override in DbSQLModel."""

    def commit( self ):
        """Explicitly commit the current transaction."""
        session = self._get_session()
        if session is None:
            raise RuntimeError( "commit() can only be called within a context manager" )
        session.commit()

    def rollback( self ):
        """Explicitly rollback the current transaction."""
        session = self._get_session()
        if session is None:
            raise RuntimeError( "rollback() can only be called within a context manager" )
        session.rollback()


class DbSQLModel( MixinConnect, MixinName ):
    INFO   = info.InfoSQLModel
    BODY   = body.BodySQLModel
    RECORD = record.RecordSQLModel

    def __init__( self, url='sqlite:///:memory:', dbType=Db, **kw ):
        self.engine = self._initEngine( url, **kw )
        self.dbType = dbType
        self._session_lock = threading.RLock()
        super().__init__()

    def dispose( self ):
        """Close the engine and its connection pool. Idempotent."""
        if self.engine is not None:
            self.engine.dispose( close=True )
            self.engine = None

    @classmethod
    def _initEngine( cls, url, **kw ):
        if url.startswith( "sqlite" ):
            from sqlalchemy.pool import StaticPool

            connect_args = dict( kw.pop( "connect_args", None ) or {})
            connect_args.setdefault( "check_same_thread", False )
            kw[ "connect_args" ] = connect_args
            kw.setdefault( "poolclass", StaticPool )

        engine = create_engine( url, **kw )
        SQLModel.metadata.create_all( engine )
        if url.startswith( "sqlite" ) and ":memory:" not in url:
            with engine.connect() as conn:
                conn.execute( text( "PRAGMA journal_mode=WAL" ))
                conn.execute( text( "PRAGMA busy_timeout=5000" ))
                conn.commit()
        return engine

    def _with_session( self, fn, *, commit=True ):
        """
        Run fn(session). If we have an active context-manager session, use it
        (no commit). Otherwise create a new Session, run fn, and commit on success.
        """
        # SQLite StaticPool shares one connection. Parallel catalog reads
        # from a thread pool must not use that connection at the same time.
        with self._session_lock:
            session = self._get_session()
            if session is not None:
                return fn( session )
            with Session( self.engine ) as session:
                try:
                    result = fn( session )
                    if commit:
                        session.commit()
                    return result
                except Exception:
                    session.rollback()
                    raise

    def post( self, obj, name=None, **infokw ):
        name = self._processName( name )
        model = self._post( obj, name=name, **infokw )

        def op( session ):
            sqlModel = model.asSQLModel()
            session.add( sqlModel )
            session.flush()
            self._refreshWithSession( session, sqlModel )
            return sqlModel.asModel()

        return self._with_session( op )

    def _post( self, obj, name=None, **infokw ):
        name = self._processName( name )
        return self.dbType._post( obj, name=name, **infokw )

    def postAll( self, objs ):
        models    = [ self._post( o ) for o in objs ]
        sqlModels = [ model.asSQLModel() for model in models ]

        def op( session ):
            session.add_all( sqlModels )
            session.flush()
            for sqlModel in sqlModels:
                self._refreshWithSession( session, sqlModel )
            return [ m.asModel() for m in sqlModels ]

        return self._with_session( op )

    def getAll( self ):
        query = self._makeQuery( select( self.RECORD ))

        def op( session ):
            return [ r.asModel() for r in session.exec( query ).all() ]

        return self._with_session( op, commit=False )

    def listRecords(
        self,
        *,
        filters  : CatalogRecordFilter | None = None,
        sort_key : str                      = "name",
        sort_dir : str                      = "asc",
        offset   : int                      = 0,
        limit    : int | None               = None,
    ) -> tuple[ list[ record.Record ], int ]:
        """
        SQL-backed catalog query with optional filters, sort, and pagination.
        """
        base_query = (
            select( self.RECORD )
            .join( self.RECORD.info )
            .join( self.RECORD.body )
        )

        where_clauses = []
        if filters is not None and not filters.is_empty():
            where_clauses = build_record_filter_clauses(
                filters,
                record_table = self.RECORD,
                info_table   = self.INFO,
                body_table   = self.BODY,
            )

        if where_clauses:
            base_query = base_query.where( and_( *where_clauses ) if len( where_clauses ) > 1 else where_clauses[ 0 ] )

        count_query = (
            select( func.count())
            .select_from( self.RECORD )
            .join( self.RECORD.info )
            .join( self.RECORD.body )
        )
        if where_clauses:
            count_query = count_query.where( and_( *where_clauses ) if len( where_clauses ) > 1 else where_clauses[ 0 ] )

        order_col = self._sort_column( sort_key )
        if order_col is not None:
            order_expr = order_col.desc() if sort_dir == "desc" else order_col.asc()
            base_query = base_query.order_by( order_expr, self.RECORD.id.asc())
        else:
            base_query = base_query.order_by( self.INFO.name.asc(), self.RECORD.id.asc())

        if limit is not None:
            base_query = base_query.offset( max( 0, offset )).limit( max( 0, limit ))

        query = self._makeQuery( base_query )

        def op( session ):
            total = session.exec( count_query ).one()
            rows  = session.exec( query ).all()
            return [ r.asModel() for r in rows ], int( total )

        return self._with_session( op, commit=False )

    @classmethod
    def _sort_column( cls, sort_key: str ):
        mapping = {
            "name"         : cls.INFO.name,
            "id"           : cls.RECORD.id,
            "bodyModel"    : cls.BODY.model,
            "dateCreated"  : cls.INFO.date_created,
            "dateModified" : cls.INFO.date_modified,
        }
        return mapping.get( sort_key )

    def getNameList( self, group: str | None = None ) -> list[ str ]:
        """
        Return ``info.name`` for every record (optionally group-filtered), ordered by name.

        Metadata-only SQL — does not load body payloads. ``group=None`` returns
        every name; otherwise matches ``name == group`` or ``name LIKE 'group-%'``
        with LIKE metacharacters escaped.
        """
        query = select( self.INFO.name )
        if group is not None:
            query = query.where( self._groupClause( group ))
        query = query.order_by( self.INFO.name )

        def op( session ):
            return list( session.exec( query ).all() )

        return self._with_session( op, commit=False )

    def latestNameInGroup( self, group: str ) -> str | None:
        """
        Return the newest ``info.name`` in *group* by ``date_created`` (ties by record id).

        Metadata-only SQL with ``ORDER BY date_created DESC, record.id DESC LIMIT 1``.
        Returns ``None`` when no records match the group prefix.
        """
        query = (
            select( self.INFO.name )
            .join( self.RECORD, self.RECORD.info_id == self.INFO.id )
            .where( self._groupClause( group ))
            .order_by( self.INFO.date_created.desc(), self.RECORD.id.desc() )
            .limit( 1 )
        )

        def op( session ):
            return session.exec( query ).first()

        return self._with_session( op, commit=False )

    @classmethod
    def _groupClause( cls, group: str ):
        """SQL ``WHERE`` clause for ``name == group OR name LIKE 'group-%'`` (escaped)."""
        escaped = (
            group.replace( "\\", "\\\\" )
                 .replace( "%",  "\\%" )
                 .replace( "_",  "\\_" )
        )
        return or_(
            cls.INFO.name == group,
            cls.INFO.name.like( f"{escaped}-%", escape="\\" ),
        )

    def getByName( self, name ):
        name = self._processName( name )
        query = self._makeNameQuery( name )
        return self._get( query )

    def getById( self, id ):
        query = self._makeIdQuery( id )
        return self._get( query )

    def _get( self, query ):

        def op( session ):
            r = session.exec( query ).one_or_none()
            return r.asModel() if r is not None else None

        return self._with_session( op, commit=False )

    def deleteByName( self, name ):
        name = self._processName( name )
        query = self._makeNameQuery( name )
        return self._delete( query )

    def deleteById( self, id ):
        query = self._makeIdQuery( id )
        return self._delete( query )

    def put( self, obj, name=None ):
        """
        Put (update or create) a record atomically.
        """
        name  = self._processName( name )
        model = self._post( obj, name=name )

        def op( session ):
            query    = self._makeNameQuery( name )
            sqlModel = session.exec( query ).one_or_none()
            if sqlModel:
                self._deleteWithSession( session, sqlModel )
                session.flush()
            sqlModelNew = model.asSQLModel()
            session.add( sqlModelNew )
            session.flush()
            self._refreshWithSession( session, sqlModelNew )
            return sqlModelNew.asModel()

        return self._with_session( op )

    @staticmethod
    def _refreshWithSession( session, sqlModel ):
        """ Refresh to get generated ids, including nested relationships """
        session.refresh( sqlModel )
        session.refresh( sqlModel.info )
        session.refresh( sqlModel.body )

    def _delete( self, query ):

        def op( session ):
            sqlModel = session.exec( query ).one_or_none()
            if sqlModel:
                self._deleteWithSession( session, sqlModel )
                return True
            return False

        return self._with_session( op )

    @staticmethod
    def _deleteWithSession( session, sqlModel ):
        """ Delete related objects first, then the record """
        session.delete( sqlModel.info )
        session.delete( sqlModel.body )
        session.delete( sqlModel )

    @classmethod
    def _makeNameQuery( cls, name ):
        return cls._makeQuery(
            select( cls.RECORD )
            .join( cls.RECORD.info )
            .where( cls.INFO.name == name ))

    @classmethod
    def _makeIdQuery( cls, id ):
        return cls._makeQuery(
            select( cls.RECORD )
            .where( cls.RECORD.id == id ))

    @classmethod
    def _makeQuery( cls, query ):
        return (
            query
            .options( selectinload( cls.RECORD.info ))
            .options( selectinload( cls.RECORD.body )))

    def __contains__( self, name ):
        name = self._processName( name )
        return self.getByName( name ) is not None

    def asModel( self ):
        if self.catalogPath is not None:
            return self.dbType.openCatalog( self.catalogPath )
        o = self.dbType()
        for rec in self.getAll():
            o.post( rec, name=rec.info.name )
        return o
