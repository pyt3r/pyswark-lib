import unittest

from pyswark.workflow.step.model import StepModel


class ExampleModel( StepModel ):
    x: int

    def execute( self ):
        return self.Return({ "a": self.x, "b": self.x + 1 })


class MultipleReturnModel( StepModel ):
    x: int

    def execute( self ):
        if self.x > 0:
            return self.Return({ "a": self.x })
        return self.Return({ "b": self.x })


class InvalidReturnModel( StepModel ):
    x: int

    def execute( self ):
        return { "a": self.x }


class TestStepModel( unittest.TestCase ):
    def test_getModelOutputs_extracts_literal_keys( self ):
        self.assertEqual( ExampleModel.getModelOutputs(), [ "a", "b"])

    def test_getModelOutputs_parses_subclass_execute_directly( self ):
        """Versioned subclasses must declare their own output keys (not the anchor's)."""

        class ExampleModelExtended( ExampleModel ):
            def execute( self ):
                return self.Return({ "a": self.x, "b": self.x + 1, "c": self.x + 2 })

        self.assertEqual( ExampleModelExtended.getModelOutputs(), [ "a", "b", "c"])

    def test_run_unpacks_return( self ):
        model = ExampleModel( x=2 )
        self.assertEqual( model.run(), { "a": 2, "b": 3 })

    def test_getModelOutputs_raises_on_multiple_returns( self ):
        with self.assertRaises( ValueError ):
            MultipleReturnModel.getModelOutputs()

    def test_getModelOutputs_raises_on_invalid_return_shape( self ):
        with self.assertRaises( ValueError ):
            InvalidReturnModel.getModelOutputs()


if __name__ == "__main__":
    unittest.main()
