"""
Shared workflow bridge step that renames state slots between appended workflows.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from pyswark.workflow.step.model import IODef, StepModel

if TYPE_CHECKING:
    from pyswark.workflow.step.step import Step


class StateRenameModel( StepModel ):
    """
    Pass-through slot rename between workflow segments.

    The actual ``{source: target}`` mapping lives on :attr:`Step.renameMapping`;
    :class:`ModelFrame` applies it without instantiating this model.
    """

    @classmethod
    def getModelOutputs( cls ):
        return []


def buildStateRenameStep(
    mapping: dict[ str, str ],
    *,
    io_by_target: dict[ str, IODef ] | None = None,
) -> Step:
    """
    Build a :class:`~pyswark.workflow.step.step.Step` that renames state slots.

    Parameters
    ----------
    mapping
        ``{source_state_slot: target_state_slot}`` produced by the left workflow
        and required by the right workflow under a different name.
    io_by_target
        Optional :class:`IODef` per target slot (e.g. copied from the left
        workflow schema) for container persistence hints.
    """
    from pyswark.workflow.step.step import Step

    if not mapping:
        raise ValueError( "buildStateRenameStep requires a non-empty mapping" )

    return Step(
        model            = StateRenameModel,
        inputs           = { src: src for src in mapping },
        outputs          = { tgt: tgt for tgt in mapping.values() },
        renameMapping    = dict( mapping ),
        renameIoByTarget = dict( io_by_target ) if io_by_target else None,
    )


def isStateRenameModel( model: str ) -> bool:
    """Return whether *model* resolves to :class:`StateRenameModel`."""
    from pyswark.lib.locate import locate

    path = model if isinstance( model, str ) else model.getUri()
    try:
        klass = locate( path )
    except LookupError:
        return False
    return klass is StateRenameModel
