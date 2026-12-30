import random
from pathlib import Path

from pyswark.workflow.container.state import StateContainer
from pyswark.workflow.container.workflow import WorkflowContainer


def sample_payloads(names: str = "abc", seed: int = 42) -> dict[str, dict]:
    rng = random.Random(seed)
    return {name: {"key": name, "v": rng.randint(1, 10_000)} for name in names}


def buildStateContainer(
    parent,
    output_names: str = "d",
    input_names: str = "abc",
    container_name: str = "state.gluedbc",
):
    state = StateContainer.create(Path(parent) / container_name)

    for name, payload in sample_payloads(input_names).items():
        state.add_input(f"{name}.json", payload)

    for name in output_names:
        state.add_output(f"{name}.pjson")

    return state


def buildWorkflowContainer(
    parent,
    workflow_obj,
    frame_names: str | None = "012",
    state_output_names: str = "d",
    state_input_names: str = "abc",
    container_name: str = "example-workflow.gluedbc",
):
    workflow = WorkflowContainer.create(Path(parent) / container_name)

    for name, payload in sample_payloads(state_input_names).items():
        workflow.add_input(f"{name}.json", payload)

    for name in state_output_names:
        workflow.add_output(f"{name}.pjson")

    frames = None
    if frame_names is not None:
        frames = workflow.framesContainer
        frames.add_slots(f"{name}.pjson" for name in frame_names)

    workflow.set_workflow(workflow_obj)

    return workflow, frames
