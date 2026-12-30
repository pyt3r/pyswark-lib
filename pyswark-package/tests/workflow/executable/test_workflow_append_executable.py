from pathlib import Path
from typing import Any

from pyswark.lib.pydantic import base
from pyswark.util.execution import ExecutionStatus
from pyswark.workflow.container.patch import upgradeWorkflowContainer
from pyswark.workflow.container.workflow import WorkflowContainer
from pyswark.workflow.executable.executable import Executable
from pyswark.workflow.step import Step
from pyswark.workflow.step.model import StepModel
from pyswark.workflow.workflow import Workflow

from workflow.executable.helpers import InputV
from workflow.helpers import DictCacheCatalog


class ModelD(base.BaseModel):
    d: int


class CacheableProduceModel(StepModel):
    a: InputV

    def execute(self):
        return self.Return({"out": ModelD(d=self.a.v)})


class CacheableConsumeModel(StepModel):
    mid: Any

    def execute(self):
        d = self.mid.d if hasattr(self.mid, "d") else self.mid["d"]
        return self.Return({"final": ModelD(d=d + 100)})


def _workflow_a() -> Workflow:
    return Workflow(
        steps=[
            Step(
                model=CacheableProduceModel,
                inputs={"a": "a"},
                outputs={"out": "mid"},
            ),
        ]
    )


def _workflow_b() -> Workflow:
    return Workflow(
        steps=[
            Step(
                model=CacheableConsumeModel,
                inputs={"mid": "mid"},
                outputs={"final": "final"},
            ),
        ]
    )


def _build_container(parent: Path, workflow_obj: Workflow) -> Path:
    workflow = WorkflowContainer.create(parent / "append-test.gluedbc")
    workflow.add_input("a.pjson", InputV(key="a", v=7))
    workflow.add_output("mid.pjson")
    workflow.add_output("final.pjson")
    workflow.set_workflow(workflow_obj)
    return workflow.path


def test_appended_run_reuses_cache_for_first_segment(tmp_path):
    cache = DictCacheCatalog()
    path_a = _build_container(tmp_path / "a", _workflow_a())
    Executable(path=path_a).run(
        cacheCatalog=cache,
        consumeCache=True,
        produceCache=True,
    )

    combined = _workflow_a().appendWorkflow(_workflow_b())
    path_ab = _build_container(tmp_path / "ab", combined)
    exe = Executable(path=path_ab)
    exe.run(cacheCatalog=cache, consumeCache=True, produceCache=True)

    details = exe.getDetails()
    assert len(details) == 2
    assert details.iloc[0]["model"] == "CacheableProduceModel"
    assert details.iloc[0]["cacheHit"]
    assert details.iloc[0]["status"] == ExecutionStatus.SUCCESS
    assert not details.iloc[1]["cacheHit"]
    assert exe.getStateContainer().outputs.extract("final").d == 107


def test_upgrade_container_extends_frames_and_runs_appended_workflow(tmp_path):
    path = _build_container(tmp_path, _workflow_a())
    combined = _workflow_a().appendWorkflow(_workflow_b())
    upgradeWorkflowContainer(path, combined)

    exe = Executable(path=path)
    exe.run()

    assert len(exe.getWorkflow().steps) == 2
    assert set(exe.getFramesContainer().names()) == {"0", "1"}
    assert exe.getStateContainer().outputs.extract("final").d == 107
