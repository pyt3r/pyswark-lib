import json

import pytest
from pyswark.workflow.executable.execution_details import ExecutionDetails
from pyswark.workflow.result_view import (
    PreviewResultView,
    ResultView,
    TableResultView,
    WorkflowResultView,
    read_result_views,
    write_result_views,
)
from pyswark.workflow.step import Step
from pyswark.workflow.step.model import StepModel
from pyswark.workflow.workflow import Workflow


class _Noop(StepModel):
    def execute(self):
        return self.Return({})


def _workflow():
    return Workflow(steps=[Step(model=_Noop, inputs={}, outputs={})])


def test_workflow_result_view_defaults():
    view = WorkflowResultView()

    assert view.id == "workflow"
    assert view.label == "Workflow"
    assert view.kind == "workflow"
    assert view.stateSlot is None
    assert view.artifactPath is None


def test_preview_result_view_defaults():
    view = PreviewResultView()

    assert view.id == "preview"
    assert view.label == "Preview"
    assert view.kind == "preview"


def test_default_views_are_result_views():
    assert isinstance(WorkflowResultView(), ResultView)
    assert isinstance(PreviewResultView(), ResultView)
    assert isinstance(TableResultView(), ResultView)


def test_table_result_view_defaults():
    view = TableResultView()

    assert view.id == "table"
    assert view.label == "Table"
    assert view.kind == "table"


def test_result_view_state_slot_fields():
    view = ResultView(
        id="parsed",
        label="Parsed games",
        kind="state_slot",
        stateSlot="parsed",
        model="pyswark.workflow.step.model.StepModel",
    )

    payload = view.model_dump()

    assert payload["id"] == "parsed"
    assert payload["kind"] == "state_slot"
    assert payload["stateSlot"] == "parsed"
    assert payload["model"] == "pyswark.workflow.step.model.StepModel"


def test_default_returns_preview_table_workflow():
    views = _workflow().getResultViews()

    assert len(views) == 3
    assert isinstance(views[0], PreviewResultView)
    assert isinstance(views[1], TableResultView)
    assert isinstance(views[2], WorkflowResultView)


def test_subclass_can_extend_views():
    class CustomWorkflow(Workflow):
        def getResultViews(self):
            return super().getResultViews() + [
                ResultView(
                    id="extra",
                    label="Extra",
                    kind="artifact_path",
                    artifactPath="outputs.gluedbc/extra.pjson",
                ),
            ]

    wf = CustomWorkflow(steps=[Step(model=_Noop, inputs={}, outputs={})])

    views = wf.getResultViews()

    assert [v.id for v in views] == ["preview", "table", "workflow", "extra"]
    assert views[3].artifactPath == "outputs.gluedbc/extra.pjson"


def test_write_and_read_result_views_round_trip(tmp_path):
    path = tmp_path / ".resultViews.pjson"
    views = _workflow().getResultViews()

    write_result_views(path, views)
    loaded = read_result_views(path)

    assert [v.id for v in loaded] == ["preview", "table", "workflow"]


def test_read_result_views_missing_returns_none(tmp_path):
    assert read_result_views(tmp_path / "missing.pjson") is None


def test_read_result_views_unreadable_returns_none(tmp_path):
    path = tmp_path / "broken.pjson"
    path.write_text("not-pjson")

    assert read_result_views(path) is None


def test_read_result_views_invalid_payload_returns_none(tmp_path):
    path = tmp_path / "views.pjson"
    path.write_text(json.dumps({"views": "nope"}))

    assert read_result_views(path) is None


def test_read_result_views_wrong_model_returns_none(tmp_path):
    path = tmp_path / "views.pjson"
    path.write_text(ExecutionDetails().toJson())

    assert read_result_views(path) is None


def test_write_result_views_rejects_duplicate_ids(tmp_path):
    views = [
        PreviewResultView(),
        ResultView(id="preview", label="Again", kind="preview"),
    ]

    with pytest.raises(ValueError, match="duplicate result view id"):
        write_result_views(tmp_path / "views.pjson", views)
