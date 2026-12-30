"""
Execution context for workflow runtimes.

Defines :class:`PeerRef` and :class:`ExecutionContext` so executables can
resolve peer state when a host provides that context.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pydantic import model_validator

from pyswark.lib.pydantic import base

if TYPE_CHECKING:
    from pyswark.workflow.executable.executable import Executable


_NOT_IN_CONTEXT = "step is not running with an execution context"


class PeerRef( base.BaseModel ):
    """
    Reference to a peer executable's persisted state slot.

    Exactly one of *group* or *executableId* must be set for resolution.
    """

    group        : str | None = None
    executableId : str | None = None
    stateSlot    : str

    @model_validator( mode="after" )
    def _peer_target( self ):
        has_group = bool( self.group )
        has_id    = bool( self.executableId )
        if has_group == has_id:
            raise ValueError(
                "PeerRef requires exactly one of group or executableId",
            )
        return self


class ExecutionContext( ABC ):
    """
    Runtime context for an executable.

    Threaded from :meth:`~pyswark.workflow.executable.executable.Executable.execute`
    into :class:`~pyswark.workflow.step.model.StepModel` instances.
    """

    arenaRoot    : Path | None
    executableId : str | None

    @abstractmethod
    def resolvePeer(
        self,
        *,
        group: str | None = None,
        executableId: str | None = None,
    ) -> Executable:
        """Load a peer :class:`~pyswark.workflow.executable.executable.Executable`."""

    @abstractmethod
    def readPeerState( self, peer: PeerRef ) -> Any:
        """Read *peer.stateSlot* from the resolved peer's persisted state."""

    def peerStateSignature( self, peer: PeerRef ) -> str:
        """
        Stable signature fragment for frame-cache keys.

        Default hashes the peer state value via
        :meth:`~pyswark.lib.pydantic.base.BaseModel.signature` or primitive
        signatures when applicable.
        """
        from pyswark.core.models import primitive
        from pyswark.lib.pydantic import base as pydantic_base

        value = self.readPeerState( peer )
        if isinstance( value, pydantic_base.BaseModel ):
            return value.signature()
        if isinstance( value, primitive.Base ):
            return value.signature()
        if type( value ) in primitive.TYPES:
            return primitive.TYPES[ type( value )]( value ).signature()
        raise TypeError(
            f"peer state for {peer!r} must be a BaseModel or primitive for cache keys; "
            f"got {type( value ).__name__}",
        )


class NullExecutionContext( ExecutionContext ):
    """Placeholder when no execution context is available (unit tests, direct model runs)."""

    def __init__( self ):
        self.arenaRoot    = None
        self.executableId = None

    def resolvePeer(
        self,
        *,
        group: str | None = None,
        executableId: str | None = None,
    ) -> Executable:
        raise RuntimeError( _NOT_IN_CONTEXT )

    def readPeerState( self, peer: PeerRef ) -> Any:
        raise RuntimeError( _NOT_IN_CONTEXT )
