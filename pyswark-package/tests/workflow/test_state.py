import unittest

from pyswark.workflow.state import State, StateFromContainer, StateWithGlueDb


class TestState( unittest.TestCase ):
    def setUp( self ):
        self.backend = { "a": 1, "b": 2 }
        self.state = State( backend=self.backend.copy(), mutable=False )

    def test_create_builds_state_instance( self ):
        created = State.create( backend={ "x": 10 }, mutable=True )
        self.assertIsInstance( created, State )
        self.assertEqual( created.extract( "x" ), 10 )
        self.assertTrue( created.mutable )

    def test_extract_returns_value( self ):
        self.assertEqual( self.state.extract( "a" ), 1 )

    def test_post_disallows_mutation_when_immutable( self ):
        with self.assertRaises( ValueError ):
            self.state.post( 3, name="a" )

    def test_post_allows_new_key_when_immutable( self ):
        self.state.post( 3, name="c" )
        self.assertEqual( self.state.extract( "c" ), 3 )

    def test_post_allows_mutation_when_mutable( self ):
        mutable_state = State( backend=self.backend.copy(), mutable=True )
        mutable_state.post( 10, name="a" )
        self.assertEqual( mutable_state.extract( "a" ), 10 )

    def test_delete_removes_key( self ):
        mutable_state = State( backend=self.backend.copy(), mutable=True )
        mutable_state.delete( "a" )
        self.assertNotIn( "a", mutable_state.backend )

    def test_get_names_returns_sorted_backend_keys( self ):
        self.assertEqual( self.state.getNames(), [ "a", "b" ])

    def test_filter_returns_new_state_with_selected_names( self ):
        filtered = self.state.filter([ "a"])
        self.assertIsInstance( filtered, State )
        self.assertEqual( filtered.backend, { "a": 1 })
        self.assertEqual( filtered.mutable, self.state.mutable )

    def test_rename_returns_new_state_with_renamed_keys( self ):
        renamed = self.state.rename({ "a": "alpha", "b": "beta" })
        self.assertIsInstance( renamed, State )
        self.assertEqual( renamed.backend, { "alpha": 1, "beta": 2 })
        self.assertEqual( renamed.mutable, self.state.mutable )


class TestStateWithGlueDb( unittest.TestCase ):
    def test_get_names_from_dict_init( self ):
        state = StateWithGlueDb( backend={ "b": 2, "a": 1 })
        self.assertEqual( state.getNames(), [ "a", "b" ])


if __name__ == "__main__":
    unittest.main()
