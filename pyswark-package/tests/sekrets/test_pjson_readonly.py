"""
Sekrets hub child stored as a static ``.pjson`` catalog must be readable on a
read-only filesystem (mirrors the ``-v sekrets:/sekrets:ro`` Docker mount).
"""
import os
import pathlib
import shutil
import stat
import tempfile
import unittest

from pyswark.core.io import api as io_api

from pyswark.gluedb import hub as gluedb_hub
from pyswark.sekrets import db as sekrets_db
from pyswark.sekrets.models import generic as generic_model


class TestPjsonHubChildReadOnly( unittest.TestCase ):

    def setUp( self ):
        self.tempdir = pathlib.Path( tempfile.mkdtemp() )
        db = sekrets_db.Db()
        db.post(
            generic_model.Sekret( sekret="top-secret", description="test" ),
            name="alice",
        )
        self.uri = self.tempdir / "TEST.pjson"
        io_api.write( db, self.uri, datahandler="pjson" )

    def tearDown( self ):
        os.chmod( self.tempdir, stat.S_IRWXU )
        shutil.rmtree( self.tempdir )

    def test_extractFromDb_works_on_read_only_dir( self ):
        os.chmod( self.tempdir, stat.S_IRUSR | stat.S_IXUSR )

        h = gluedb_hub.Hub()
        h.post( str( self.uri ), name="TEST" )

        sekret = h.extractFromDb( "TEST", "alice" )
        self.assertEqual( sekret[ "sekret"], "top-secret" )
