from pathlib import Path
import shutil
import tempfile
import unittest

from pyswark.core.io import api
from pyswark.lib.pydantic import base

from pyswark.workflow.container.state import StateContainer

from workflow.container.helpers import buildStateContainer


class ModelD( base.BaseModel ):
    d: int = 1


class StateTestCases( unittest.TestCase ):
    def setUp( self ):
        self.tempdir = tempfile.mkdtemp()
        self.stateBuilder = buildStateContainer( self.tempdir )
        self.state = self.stateBuilder.asContainer()

    def tearDown( self ):
        shutil.rmtree( self.tempdir )

    def test_layout_has_state_hub_and_nested_gluedb( self ):
        root = self.stateBuilder.path
        self.assertTrue((root / "state.db" ).exists( ))
        self.assertTrue((root / "inputs.gluedbc" / "inputs.db" ).exists( ))
        self.assertTrue((root / "outputs.gluedbc" / "outputs.db" ).exists( ))
        h = api.read( root / "state.db" )
        self.assertEqual( set( h.getNames( )), { "inputs", "outputs" })

    def test_validation_rejects_overlapping_names( self ):
        p = Path( self.tempdir ) / "overlap"
        overlap_state = buildStateContainer( p, output_names="ad" )
        with self.assertRaises( ValueError ) as ctx:
            StateContainer( path=overlap_state.path )

        self.assertIn( "common names", str( ctx.exception ))

    def test_extract_input_side( self ):
        self.assertEqual( self.state.extract( "a" )[ "key" ], "a" )

    def test_extract_unknown_raises( self ):
        with self.assertRaises( ValueError ) as ctx:
            self.state.extract( "missing" )
        self.assertIn( "not found", str( ctx.exception ))

    def test_post_and_extract_output_side( self ):
        d = ModelD()
        self.state.post( d, "d" )
        self.assertEqual( self.state.extract( "d" ), d )
