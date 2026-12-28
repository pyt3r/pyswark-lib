"""
Shared I/O definition for workflow state slots and GlueDb hub records.

:class:`IoDef` is the single model for persistence hints: GlueDb leaf extensions,
read/write handlers, and optional URIs. Workflow :class:`~pyswark.workflow.step.model.StepModel`
``ioDefs`` and :class:`~pyswark.workflow.workflow.StateSchema` ``ioBySlot`` use schema-only
instances (typically ``uri`` empty ). Container builders merge :meth:`hubPutKwargs` into
hub posts; :class:`~pyswark.gluedb.models.iomodel.IoModel` inherits the same fields via
:class:`~pyswark.core.io.iohandler.IoHandler`.
"""

from pathlib import Path
from typing import Any

from pydantic import Field, field_validator

from pyswark.lib.pydantic import base


DEFAULT_STATE_SLOT_EXTENSION = "pjson"
"""Default filename extension segment for GlueDb state slots (no leading dot; e.g. ``pjson`` → ``slot.pjson``)."""


class IoDef( base.BaseModel ):
    """
    How a state slot or GlueDb I/O record is named and read/written.

    **Workflow schema** — ``extension`` and optional ``datahandler`` / ``kw`` (and write-side
    counterparts ) without a ``uri``; :class:`~pyswark.workflow.workflow.Workflow` fills
    ``StateSchema.ioBySlot`` from each step's :class:`~pyswark.workflow.step.model.StepModel`
    ``ioDefs``.

    **GlueDb hub** — set ``uri`` (and optionally ``uriWrite``) when posting; builders call
    :meth:`hubPutKwargs` and pass ``uri`` separately.
    """

    extension         : str = DEFAULT_STATE_SLOT_EXTENSION
    uri               : str = ""
    datahandler       : str = ""
    kw                : dict = Field( default_factory=dict )
    uriWrite          : str = ""
    datahandlerWrite  : str = ""
    kwWrite           : dict = Field( default_factory=dict )

    @field_validator( "uri", "uriWrite", mode="before" ) 
    def _uri_path( cls, v ):
        if isinstance( v, Path ):
            return str( v )
        return v

    @field_validator( "extension", mode="after" ) 
    def _extension( cls, v: str ) -> str:
        s = ( v or "" ).lstrip( "." ).strip()
        return s if s else DEFAULT_STATE_SLOT_EXTENSION

    def normalizedExtension( self ) -> str:
        """Bare extension segment (no leading dot )."""
        return self._extension( self.extension )

    def slotBasename( self, slot_name: str ) -> str:
        """Leaf filename for a state slot, e.g. ``uri.txt``."""
        return f"{slot_name}.{self.normalizedExtension( )}"

    def hubPutKwargs( self ) -> dict[ str, Any ]:
        """
        Keyword arguments for GlueDb hub ``put`` / :class:`~pyswark.gluedb.models.iomodel.IoModel`
        construction, excluding ``uri`` (set by the caller when posting ).
        """
        out: dict[ str, Any ] = { "extension": self.normalizedExtension() }
        if self.datahandler:
            out[ "datahandler" ] = self.datahandler
        if self.kw:
            out[ "kw" ] = self.kw
        if self.uriWrite:
            out[ "uriWrite" ] = self.uriWrite
        if self.datahandlerWrite:
            out[ "datahandlerWrite" ] = self.datahandlerWrite
        if self.kwWrite:
            out[ "kwWrite" ] = self.kwWrite
        return out
