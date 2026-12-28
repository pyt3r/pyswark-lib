"""Unit tests for workflow append / composition."""

import unittest

from pyswark.lib.pydantic import ser_des

from pyswark.workflow.state import State
from pyswark.workflow.step import Step
from pyswark.workflow.step.model import StepModel
from pyswark.workflow.step.rename import StateRenameModel, buildStateRenameStep, isStateRenameModel
from pyswark.workflow.workflow import Workflow, resolveAppendMapping


class ProduceA( StepModel ):
    def execute( self ):
        return self.Return({ "a": 1 })


class ConsumeAProduceB( StepModel ):
    a: int

    def execute( self ):
        return self.Return({ "b": self.a + 1 })


class ConsumeXProduceY( StepModel ):
    x: int

    def execute( self ):
        return self.Return({ "y": self.x * 2 })


class ConsumeBProduceC( StepModel ):
    b: int

    def execute( self ):
        return self.Return({ "c": self.b + 10 })


class TestWorkflowAppend( unittest.TestCase ):

    def _left( self ) -> Workflow:
        return Workflow( steps=[
            Step( model=ProduceA, inputs={}, outputs={ "a": "left.a" }),
            Step(
                model=ConsumeAProduceB,
                inputs={ "left.a": "a" },
                outputs={ "b": "left.b" },
            ),
        ])

    def _right_same_name( self ) -> Workflow:
        return Workflow( steps=[
            Step(
                model=ConsumeBProduceC,
                inputs={ "left.b": "b" },
                outputs={ "c": "right.c" },
            ),
        ])

    def _right_renamed( self ) -> Workflow:
        return Workflow( steps=[
            Step(
                model=ConsumeXProduceY,
                inputs={ "renamed.x": "x" },
                outputs={ "y": "right.y" },
            ),
        ])

    def test_resolve_append_mapping_same_name_needs_no_bridge( self ):
        bridge = resolveAppendMapping( self._left(), self._right_same_name(), None )
        self.assertEqual( bridge, {})

    def test_append_same_name_omits_rename_step( self ):
        combined = self._left().appendWorkflow( self._right_same_name())
        self.assertEqual( len( combined.steps ), 3 )
        self.assertFalse( any( isStateRenameModel( s.model ) for s in combined.steps ))

    def test_append_same_name_schema( self ):
        combined = self._left().appendWorkflow( self._right_same_name())
        schema   = combined.getStateSchema()
        self.assertEqual( schema.requiredInputs, [])
        self.assertEqual( schema.producesOutputs, [ "left.a", "left.b", "right.c" ])

    def test_resolve_append_mapping_requires_explicit_rename( self ):
        with self.assertRaises( ValueError ) as ctx:
            resolveAppendMapping( self._left(), self._right_renamed(), None )
        self.assertIn( "renamed.x", str( ctx.exception ))

    def test_append_with_rename_inserts_bridge_step( self ):
        combined = self._left().appendWorkflow(
            self._right_renamed(),
            mapping={ "left.b": "renamed.x" },
        )
        self.assertEqual( len( combined.steps ), 4 )
        bridge = combined.steps[ 2 ]
        self.assertTrue( isStateRenameModel( bridge.model ))
        self.assertEqual( bridge.renameMapping, { "left.b": "renamed.x" })

    def test_append_with_rename_schema( self ):
        combined = self._left().appendWorkflow(
            self._right_renamed(),
            mapping={ "left.b": "renamed.x" },
        )
        schema = combined.getStateSchema()
        self.assertEqual( schema.requiredInputs, [])
        self.assertIn( "renamed.x", schema.producesOutputs )
        self.assertIn( "right.y", schema.producesOutputs )

    def test_append_unknown_source_raises( self ):
        with self.assertRaises( ValueError ) as ctx:
            self._left().appendWorkflow(
                self._right_renamed(),
                mapping={ "missing": "renamed.x" },
            )
        self.assertIn( "missing", str( ctx.exception ))

    def test_append_toJson_round_trip_with_rename( self ):
        combined = self._left().appendWorkflow(
            self._right_renamed(),
            mapping={ "left.b": "renamed.x" },
        )
        restored = ser_des.fromJson( combined.toJson())
        self.assertEqual( restored, combined )
        self.assertTrue( isStateRenameModel( restored.steps[ 2 ].model ))

    def test_build_state_rename_step_executes_passthrough( self ):
        step  = buildStateRenameStep({ "src": "dst" })
        frame = step.createFrame( 0 )
        state = State( backend={ "src": 42 }, mutable=True )
        outputs, error = frame.execute( state )
        self.assertIsNone( error )
        self.assertEqual( outputs, { "dst": 42 })

    def test_state_rename_model_validation_requires_mapping( self ):
        workflow = Workflow( steps=[
            Step(
                model=StateRenameModel,
                inputs={},
                outputs={},
            ),
        ])
        with self.assertRaises( ValueError ) as ctx:
            workflow.validate( State( backend={}))
        self.assertIn( "renameMapping", str( ctx.exception ))


if __name__ == "__main__":
    unittest.main()
