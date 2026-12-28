"""Unit tests for ``pyswark.workflow.graph``."""

import unittest

from pyswark.workflow.graph import buildGraphSpec, buildStateDependencyMatrix
from pyswark.workflow.step import Step
from pyswark.workflow.step.model import StepModel
from pyswark.workflow.workflow import Workflow


class ProduceA( StepModel ):
    def execute( self ):
        return self.Return({ "a": 1 })


class ConsumeAProduceBC( StepModel ):
    a: int

    def execute( self ):
        return self.Return({ "b": self.a + 1, "c": self.a + 2 })


class ConsumeCProduceD( StepModel ):
    c: int

    def execute( self ):
        return self.Return({ "d": self.c * 2 })


class PassThrough( StepModel ):
    x: dict

    def execute( self ):
        return self.Return({ "y": self.x })


class AddModel( StepModel ):
    a: int
    b: int

    def execute( self ):
        return self.Return({ "c": self.a + self.b })


class TestWorkflowGraph( unittest.TestCase ):

    def _abc_workflow( self ) -> Workflow:
        return Workflow( steps=[
            Step( model=ProduceA, inputs={}, outputs={ "a": "a" }),
            Step(
                model=ConsumeAProduceBC,
                inputs={ "a": "a" },
                outputs={ "b": "b", "c": "c" },
            ),
            Step(
                model=ConsumeCProduceD,
                inputs={ "c": "c" },
                outputs={ "d": "d" },
            ),
        ])

    def test_dependency_matrix_abc_chain( self ):
        matrix = self._abc_workflow().getStateDependencyMatrix()
        self.assertEqual( matrix.slots, [ "a", "b", "c", "d" ])
        idx = { name: i for i, name in enumerate( matrix.slots )}

        def cell( row: str, col: str ) -> bool:
            return matrix.depends[ idx[ row ]][ idx[ col ]]

        def direct( row: str, col: str ) -> bool:
            return matrix.directDepends[ idx[ row ]][ idx[ col ]]

        self.assertFalse( cell( "a", "a" ))
        self.assertFalse( cell( "a", "b" ))
        self.assertTrue( cell( "b", "a" ))
        self.assertTrue( cell( "c", "a" ))
        self.assertTrue( cell( "d", "a" ))
        self.assertTrue( cell( "d", "c" ))
        self.assertFalse( cell( "d", "b" ))

        # Direct matrix: only single-step producer↔consumer pairs.
        self.assertTrue( direct( "b", "a" ))
        self.assertTrue( direct( "c", "a" ))
        self.assertTrue( direct( "d", "c" ))
        # `d` does not directly consume `a` (only the intermediate step does).
        self.assertFalse( direct( "d", "a" ))

    def test_graph_spec_has_start_and_state_nodes( self ):
        spec = self._abc_workflow().getGraphSpec()
        kinds = { node.kind for node in spec.nodes }
        self.assertIn( "start", kinds )
        self.assertIn( "step", kinds )
        self.assertIn( "state", kinds )
        self.assertEqual( spec.externalInputs, [])

    def test_graph_spec_external_inputs_from_schema( self ):
        wf = Workflow( steps=[
            Step(
                model=AddModel,
                inputs={ "external.a": "a", "external.b": "b" },
                outputs={ "c": "external.c" },
            ),
        ])
        spec = wf.getGraphSpec()
        self.assertEqual( spec.externalInputs, [ "external.a", "external.b" ])
        start_edges = [ e for e in spec.edges if e.kind == "external" ]
        self.assertEqual( len( start_edges ), 2 )

    def test_graph_spec_uses_state_slots_for_depends_edges( self ):
        wf = Workflow( steps=[
            Step( model=PassThrough, inputs={ "a": "x" }, outputs={ "y": "mid" }),
            Step( model=PassThrough, inputs={ "mid": "x" }, outputs={ "y": "out" }),
        ])
        spec = wf.getGraphSpec()
        depends = [ e for e in spec.edges if e.kind == "depends" ]
        self.assertEqual( len( depends ), 1 )
        self.assertEqual( depends[ 0 ].label, "mid" )

    def test_to_dot_contains_nodes_and_edges( self ):
        dot = self._abc_workflow().toDot()
        self.assertIn( "digraph Workflow", dot )
        self.assertIn( '"step:0"', dot )
        self.assertIn( '"state:a"', dot )
        self.assertIn( "->", dot )


if __name__ == "__main__":
    unittest.main()
