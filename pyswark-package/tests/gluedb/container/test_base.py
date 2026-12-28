from contextlib import redirect_stdout
import io
import shutil
import tempfile
import unittest

from pyswark.gluedb.container.base import BaseContainer

from gluedb.container.helpers import buildSimpleContainer


class TestableBase( BaseContainer ):
    def getNames( self ):
        return self.ioHub.getNames()

    def extract( self, name ):
        raise NotImplementedError

    def post( self, obj, name ):
        raise NotImplementedError


class BaseTestCases( unittest.TestCase ):
    def setUp( self ):
        self.tempdir = tempfile.mkdtemp()

    def tearDown( self ):
        shutil.rmtree( self.tempdir )

    def test_writes_gluedb_when_missing_and_hub_given( self ):
        simple = buildSimpleContainer( self.tempdir )
        container_path = simple.path
        io_hub = simple.ioHub
        gluedb_path = container_path / "sample.db"
        gluedb_path.unlink()
        self.assertFalse( gluedb_path.exists( ))

        base = TestableBase( path=container_path, ioHub=io_hub )

        self.assertTrue( gluedb_path.exists( ))
        self.assertEqual( base.getNames(), [ "a", "b", "c", "d"])

    def test_reads_gluedb_when_present_and_hub_not_given( self ):
        simple = buildSimpleContainer( self.tempdir )
        container_path = simple.path
        io_hub = simple.ioHub
        first = TestableBase( path=container_path, ioHub=io_hub )
        self.assertTrue((container_path / "sample.db" ).exists( ))

        second = TestableBase( path=container_path )
        self.assertEqual( second.getNames(), first.getNames( ))

    def test_invalid_extra_names_raise( self ):
        simple = buildSimpleContainer( self.tempdir )
        container_path = simple.path
        io_hub = simple.ioHub
        _ = TestableBase( path=container_path, ioHub=io_hub )
        (container_path / "unexpected.json" ).write_text( "{}" )

        with self.assertRaises( ValueError ) as ctx:
            TestableBase( path=container_path )
        self.assertIn( "extra names found", str( ctx.exception ))

    def test_tree_prints_box_drawing_structure( self ):
        simple = buildSimpleContainer( self.tempdir )
        container_path = simple.path
        io_hub = simple.ioHub
        base = TestableBase( path=container_path, ioHub=io_hub )

        stream = io.StringIO()
        with redirect_stdout( stream ):
            base.tree()

        output = stream.getvalue()
        self.assertIn( "sample.gluedbc/", output )
        self.assertIn( "├── a.json", output )
        self.assertIn( "└── sample.db", output )
