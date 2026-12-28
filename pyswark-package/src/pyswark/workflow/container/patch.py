"""
Upgrade persisted workflow containers when the workflow definition grows.
"""

from __future__ import annotations

from pathlib import Path

from pyswark.core.io import api
from pyswark.workflow.container.builder import Frames, State, Workflow as WorkflowBuilder
from pyswark.workflow.step.model import DEFAULT_STATE_SLOT_EXTENSION
from pyswark.workflow.workflow import Workflow


def upgradeWorkflowContainer( path: str | Path, new_workflow: Workflow ) -> Path:
    """
    Rewrite ``workflow.pjson``, sync frame hub slots, and add missing output slots.

    Parameters
    ----------
    path
        Workflow container root (``*.gluedbc``).
    new_workflow
        Replacement workflow definition (e.g. from ``left.appendWorkflow(right)``).

    Returns
    -------
    Path
        The container root path.
    """
    root    = Path( path )
    builder = WorkflowBuilder( path=root )
    builder.validate()

    workflow_uri = f"workflow.{DEFAULT_STATE_SLOT_EXTENSION}"
    api.write( new_workflow, root / workflow_uri, overwrite=True )

    frames_path = root / builder.ioHub.acquire( "frames" ).uri
    frames      = Frames( path=frames_path )
    frames.validate()
    frames.ensureFrameSlots( new_workflow )

    state_path = root / builder.ioHub.acquire( "state" ).uri
    state      = State( path=state_path )
    state.validate()
    state.ensureOutputSlots( new_workflow.getStateSchema())

    return root
