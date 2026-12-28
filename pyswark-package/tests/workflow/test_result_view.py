"""Unit tests for ``pyswark.workflow.result_view`` and ``Workflow.getResultViews``."""

import unittest

from pyswark.workflow.result_view import PreviewResultView, ResultView, TableResultView, WorkflowResultView
from pyswark.workflow.step import Step
from pyswark.workflow.step.model import StepModel
from pyswark.workflow.workflow import Workflow


class _Noop( StepModel ):
    def execute( self ):
        return self.Return({})


class ResultViewTestCases( unittest.TestCase ):

    def test_workflow_result_view_defaults( self ):
        view = WorkflowResultView()
        self.assertEqual( view.id, "workflow" )
        self.assertEqual( view.label, "Workflow" )
        self.assertEqual( view.kind, "workflow" )
        self.assertIsNone( view.stateSlot )
        self.assertIsNone( view.artifactPath )

    def test_preview_result_view_defaults( self ):
        view = PreviewResultView()
        self.assertEqual( view.id, "preview" )
        self.assertEqual( view.label, "Preview" )
        self.assertEqual( view.kind, "preview" )

    def test_default_views_are_result_views( self ):
        self.assertIsInstance( WorkflowResultView(), ResultView )
        self.assertIsInstance( PreviewResultView(), ResultView )
        self.assertIsInstance( TableResultView(), ResultView )

    def test_table_result_view_defaults( self ):
        view = TableResultView()
        self.assertEqual( view.id, "table" )
        self.assertEqual( view.label, "Table" )
        self.assertEqual( view.kind, "table" )

    def test_result_view_state_slot_fields( self ):
        view = ResultView(
            id="parsed",
            label="Parsed games",
            kind="state_slot",
            stateSlot="parsed",
            model="pyswark.workflow.step.model.StepModel",
        )
        payload = view.model_dump()
        self.assertEqual( payload[ "id" ], "parsed" )
        self.assertEqual( payload[ "kind" ], "state_slot" )
        self.assertEqual( payload[ "stateSlot" ], "parsed" )
        self.assertEqual( payload[ "model" ], "pyswark.workflow.step.model.StepModel" )


class WorkflowGetResultViewsTestCases( unittest.TestCase ):

    def _workflow( self ):
        return Workflow( steps=[ Step( model=_Noop, inputs={}, outputs={}) ])

    def test_default_returns_preview_table_workflow( self ):
        views = self._workflow().getResultViews()
        self.assertEqual( len( views ), 3 )
        self.assertIsInstance( views[ 0 ], PreviewResultView )
        self.assertIsInstance( views[ 1 ], TableResultView )
        self.assertIsInstance( views[ 2 ], WorkflowResultView )

    def test_subclass_can_extend_views( self ):
        class CustomWorkflow( Workflow ):
            def getResultViews( self ):
                return super().getResultViews() + [
                    ResultView(
                        id   = "extra",
                        label = "Extra",
                        kind  = "artifact_path",
                        artifactPath = "outputs.gluedbc/extra.pjson",
                    ),
                ]

        wf = CustomWorkflow( steps=[ Step( model=_Noop, inputs={}, outputs={}) ])
        views = wf.getResultViews()
        self.assertEqual([ v.id for v in views ], [ "preview", "table", "workflow", "extra" ])
        self.assertEqual( views[ 3 ].artifactPath, "outputs.gluedbc/extra.pjson" )


if __name__ == "__main__":
    unittest.main()
