"""
Upgrade persisted workflow containers when the workflow definition grows.
"""

from __future__ import annotations

from pathlib import Path

from pyswark.workflow.container.workflow import WorkflowContainer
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
    with WorkflowContainer.create( path ) as container:
        container._link( "workflow" ).write( new_workflow, overwrite=True )
        container.framesContainer.ensure_frame_slots( new_workflow )
        container.stateContainer.ensure_output_slots( new_workflow.getStateSchema())
        return container.path
