import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pyswark.core.models import record
from pyswark.core.models.body import Body
from pyswark.core.models.info import Info
from pyswark.core.models.record_filter import CatalogRecordFilter, FilterEntrySpec
from pyswark.gluedb import db as gluedb_db
from pyswark.lib.pydantic import base


REGISTRY_MODEL = "pyswark.core.models.record.Record"


def _registry_body( *, kind: str | None = None, app: str = "baseball" ) -> Body:
    payload: dict = { "executableId": "x", "app": app, "status": "registered" }
    if kind is not None:
        payload[ "kind" ] = kind
    model = base.BaseModel()
    return Body(
        model    = REGISTRY_MODEL,
        contents = json.dumps( payload ),
    )


def _post(
    catalog,
    name: str,
    *,
    kind: str | None = None,
    created: datetime | None = None,
    app: str = "baseball",
) -> None:
    info_kw: dict = { "name": name }
    if created is not None:
        info_kw[ "date_created" ] = created
    rec = record.Record(
        info = Info( **info_kw ),
        body = _registry_body( kind=kind, app=app ),
    )
    catalog.post( rec, name=name )


class CatalogRecordFilterTestCases( unittest.TestCase ):
    def test_from_request_returns_none_when_empty( self ):
        self.assertIsNone( CatalogRecordFilter.from_request( None ))
        self.assertIsNone( CatalogRecordFilter.from_request({}))

    def test_from_request_parses_columns_and_exact_flags( self ):
        spec = CatalogRecordFilter.from_request({
            "global"        : "needle",
            "mode"          : "any",
            "columns"       : { "kind": "playbook", "dateCreated": "7d" },
            "nameExact"     : True,
            "bodyModelExact": True,
        })
        self.assertIsNotNone( spec )
        assert spec is not None
        self.assertEqual( spec.global_, "needle" )
        self.assertEqual( spec.columns[ "kind" ], "playbook" )
        self.assertIn( "name", spec.exact_columns )
        self.assertIn( "bodyModel", spec.exact_columns )


class ListRecordsFilterTestCases( unittest.TestCase ):
    def setUp( self ):
        self._td   = tempfile.TemporaryDirectory()
        self._path = Path( self._td.name ) / "registry.db"
        self._catalog = gluedb_db.Db.openCatalog( self._path )
        now = datetime.now( timezone.utc ).replace( tzinfo=None )
        _post( self._catalog, "basic-old", kind="basic", created=now - timedelta( days=30 ))
        _post( self._catalog, "basic-new", kind=None, created=now - timedelta( days=2 ))
        _post( self._catalog, "playbook-one", kind="playbook", created=now - timedelta( days=1 ))
        _post( self._catalog, "context-one", kind="context", created=now - timedelta( days=1 ))

    def tearDown( self ):
        self._catalog.dispose()
        self._td.cleanup()

    def _names( self, **kwargs ) -> list[ str ]:
        rows, _total = self._catalog.listRecords( **kwargs )
        return [ r.info.name for r in rows ]

    def test_no_filters_returns_all( self ):
        rows, total = self._catalog.listRecords()
        self.assertEqual( total, 4 )
        self.assertEqual( len( rows ), 4 )

    def test_kind_filter_playbook( self ):
        spec = CatalogRecordFilter( columns={ "kind": "playbook" })
        names = self._names( filters=spec )
        self.assertEqual( names, [ "playbook-one" ])

    def test_kind_filter_basic_includes_missing_kind( self ):
        spec = CatalogRecordFilter( columns={ "kind": "basic" })
        names = self._names( filters=spec, sort_key="name" )
        self.assertEqual( names, [ "basic-new", "basic-old" ])

    def test_date_created_since_7d( self ):
        spec = CatalogRecordFilter( columns={ "dateCreated": "7d" })
        names = self._names( filters=spec, sort_key="name" )
        self.assertEqual( names, [ "basic-new", "context-one", "playbook-one" ])

    def test_name_contains( self ):
        spec = CatalogRecordFilter( columns={ "name": "playbook" })
        names = self._names( filters=spec )
        self.assertEqual( names, [ "playbook-one" ])

    def test_global_search( self ):
        spec = CatalogRecordFilter( global_="context" )
        names = self._names( filters=spec, sort_key="name" )
        self.assertEqual( names, [ "context-one" ])

    def test_pagination_reports_filtered_total( self ):
        spec = CatalogRecordFilter( columns={ "kind": "basic" })
        rows, total = self._catalog.listRecords(
            filters  = spec,
            sort_key = "name",
            offset   = 0,
            limit    = 1,
        )
        self.assertEqual( total, 2 )
        self.assertEqual( len( rows ), 1 )
        self.assertEqual( rows[ 0 ].info.name, "basic-new" )

    def test_entry_name_contains( self ):
        spec = CatalogRecordFilter( entries=[
            FilterEntrySpec( field="name", operator="contains", value1="play" ),
        ])
        names = self._names( filters=spec, sort_key="name" )
        self.assertEqual( names, [ "playbook-one" ])

    def test_entry_kind_oneOf( self ):
        spec = CatalogRecordFilter( entries=[
            FilterEntrySpec( field="kind", operator="oneOf", value1="playbook, context" ),
        ])
        names = sorted( self._names( filters=spec ))
        self.assertEqual( names, [ "context-one", "playbook-one" ])

    def test_entry_dateCreated_gte( self ):
        spec = CatalogRecordFilter( entries=[
            FilterEntrySpec( field="dateCreated", operator="gte", value1="7d" ),
        ])
        names = sorted( self._names( filters=spec ))
        self.assertEqual( names, [ "basic-new", "context-one", "playbook-one" ])

    def test_entry_match_any_mode( self ):
        spec = CatalogRecordFilter(
            mode    = "any",
            entries = [
                FilterEntrySpec( field="name", operator="equals", value1="basic-old" ),
                FilterEntrySpec( field="kind", operator="equals", value1="context" ),
            ],
        )
        names = sorted( self._names( filters=spec ))
        self.assertEqual( names, [ "basic-old", "context-one" ])


if __name__ == "__main__":
    unittest.main()
