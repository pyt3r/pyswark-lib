from pathlib import Path

from pyswark.lib.pydantic import base
from pyswark.workflow.container.workflow import WorkflowContainer
from pyswark.workflow.step import Step
from pyswark.workflow.step.model import StepModel
from pyswark.workflow.test_support import RaisingStepModel
from pyswark.workflow.workflow import Workflow


class ModelD(base.BaseModel):
    d: int


class InputV(base.BaseModel):
    key: str
    v: int


class AddModel(StepModel):
    a: dict
    b: dict

    def execute(self):
        return self.Return({"c": ModelD(d=self.a["v"] + self.b["v"])})


class CacheableAddModel(StepModel):
    a: InputV
    b: InputV

    def execute(self):
        return self.Return({"c": ModelD(d=self.a.v + self.b.v)})


def buildFailingExecutableContainer(parent):
    parent = Path(parent)
    workflow_obj = Workflow(
        steps=[
            Step(
                model=RaisingStepModel,
                inputs={"a": "a", "b": "b"},
                outputs={"c": "d"},
            )
        ]
    )
    workflow = WorkflowContainer.create(parent / "failing-workflow.gluedbc")
    workflow.add_input("a.json", {"key": "a", "v": 1})
    workflow.add_input("b.json", {"key": "b", "v": 2})
    workflow.add_output("d.pjson")
    workflow.set_workflow(workflow_obj)
    return workflow.path


def buildExecutableContainer(parent):
    parent = Path(parent)
    workflow_obj = Workflow(
        steps=[
            Step(
                model=AddModel,
                inputs={"a": "a", "b": "b"},
                outputs={"c": "d"},
            )
        ]
    )
    workflow = WorkflowContainer.create(parent / "example-workflow.gluedbc")
    workflow.add_input("a.json", {"key": "a", "v": 1825})
    workflow.add_input("b.json", {"key": "b", "v": 410})
    workflow.add_output("d.pjson")
    workflow.set_workflow(workflow_obj)
    return workflow.path


def buildCacheableExecutableContainer(parent):
    parent = Path(parent)
    workflow_obj = Workflow(
        steps=[
            Step(
                model=CacheableAddModel,
                inputs={"a": "a", "b": "b"},
                outputs={"c": "d"},
            )
        ],
    )
    workflow = WorkflowContainer.create(parent / "cacheable-workflow.gluedbc")
    workflow.add_input("a.pjson", InputV(key="a", v=1825))
    workflow.add_input("b.pjson", InputV(key="b", v=410))
    workflow.add_output("d.pjson")
    workflow.set_workflow(workflow_obj)
    return workflow.path
