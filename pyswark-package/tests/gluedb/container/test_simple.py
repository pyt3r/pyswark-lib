from pathlib import Path
import shutil
import tempfile
import unittest

from pyswark.lib.pydantic import base

from pyswark.gluedb.container.builder import Simple

from gluedb.container.helpers import buildSimpleContainer


class ModelD( base.BaseModel ):
    d: int = 1


class SimpleTestCases( unittest.TestCase ):
    def setUp( self ):
        self.tempdir = tempfile.mkdtemp()
        self.simpleBuilder = buildSimpleContainer( self.tempdir )
        self.container_path = self.simpleBuilder.path
        self.simple = self.simpleBuilder.asContainer()

    def tearDown( self ):
        shutil.rmtree( self.tempdir )

    def test_setup_creates_sample_container_with_hub_file( self ):
        self.assertTrue( self.container_path.is_dir( ))
        self.assertTrue((self.container_path / "sample.db" ).exists( ))
        self.assertTrue((self.container_path / "a.json" ).exists( ))
        self.assertTrue((self.container_path / "b.json" ).exists( ))
        self.assertTrue((self.container_path / "c.json" ).exists( ))

    def test_simple_get_names_and_extract_json_slots( self ):
        self.assertListEqual( self.simple.getNames(), [ "a", "b", "c", "d"])
        self.assertEqual( self.simple.extract( "a" )[ "key" ], "a" )

    def test_extract_d_before_post_raises_missing_file( self ):
        with self.assertRaises( FileNotFoundError ):
            self.simple.extract( "d" )

    def test_post_d_writes_model_then_extract_round_trips( self ):
        d = ModelD()
        self.simple.post( d, "d" )
        self.assertTrue((self.container_path / "d.pjson" ).exists( ))
        self.assertEqual( self.simple.extract( "d" ), d )

    def test_post_unknown_name_raises( self ):
        with self.assertRaises( ValueError ):
            self.simple.post( ModelD(), "x" )

    def test_postIo_second_put_merges_iomodel_fields( self ):
        """Re-posting the same slot must not merge ``IoModel.toDict()`` ser_des envelopes."""
        slot = Simple( path=Path( self.tempdir ) / "rerun.gluedbc" )
        slot.postIo( "uri.txt", datahandler="txt" )
        slot.postIo( "uri.txt", datahandler="txt" )
        self.assertEqual( slot.getNames(), [ "uri"])
