from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pyswark.gluedb.container.builder import Simple
from pyswark.workflow.container.frames import FramesContainer
from pyswark.workflow.container.state import StateContainer
from pyswark.workflow.container.workflow import WorkflowContainer
from pyswark.workflow.step.model import DEFAULT_STATE_SLOT_EXTENSION, IODef
from pyswark.workflow.workflow import StateSchema, Workflow as WorkflowDefinition


def _io_suffix( suffix: str ) -> str:
    """Bare extension segment (no leading dot), e.g. ``pjson`` for ``slot.pjson``."""
    s = ( suffix or "" ).lstrip( "." ).strip()
    return s if s else DEFAULT_STATE_SLOT_EXTENSION


def _post_kwargs_from_iodef( iodef: IODef | None ) -> dict[ str, Any ]:
    if not iodef or not iodef.datahandler:
        return {}
    return { "datahandler": iodef.datahandler }


class State( Simple ):
    """State container builder with nested input/output builders."""

    inputs  : Simple | None = None
    outputs : Simple | None = None

    def validate( self ):
        super().validate()
        self.validateContainerName([ "inputs", "outputs"])

        self._ensureChildren([ ( "inputs", "inputs.gluedbc" ),
            ( "outputs", "outputs.gluedbc" ),
    ])

        self.inputs  = Simple( path=self.path / self.ioHub.acquire( "inputs" ).uri )
        self.outputs = Simple( path=self.path / self.ioHub.acquire( "outputs" ).uri )

        commonNames = set( self.inputs.getNames( )) & set( self.outputs.getNames( ))
        if commonNames:
            raise ValueError( f"inputs and outputs have common names: {commonNames}" )

    def asContainer( self ):
        return StateContainer( path=self.path, ioHub=self.ioHub )

    def postInput( self, uri, obj=None, **ioKwargs ):
        self.inputs.post( uri, obj=obj, **ioKwargs )

    def postOutput( self, uri, obj=None, **ioKwargs ):
        self.outputs.post( uri, obj=obj, **ioKwargs )

    def _postSlotsFromStateSchema(
        self,
        schema     : StateSchema,
        slot_names : list[ str ],
        *,
        suffix        : str,
        use_schema_io : bool,
        uris          : dict[ str, str ] | None,
        objects       : dict[ str, Any ] | None,
        post_slot     : Callable[ ..., None ],
        **ioKwargs,
    ):
        uris     = uris or {}
        objects  = objects or {}
        base_suf = _io_suffix( suffix )
        for name in slot_names:
            uri = uris.get( name )
            if uri is None:
                iodef = schema.ioBySlot.get( name ) if schema.ioBySlot else None
                if use_schema_io and iodef:
                    ext = _io_suffix( iodef.extension )
                else:
                    ext    = base_suf
                uri    = f"{name}.{ext}"
            iodef  = schema.ioBySlot.get( name ) if schema.ioBySlot else None
            merged = { **_post_kwargs_from_iodef( iodef ), **ioKwargs }
            post_slot( uri, obj=objects.get( name ), **merged )

    def _postInputsFromStateSchema(
        self,
        schema: StateSchema,
        *,
        suffix        : str,
        use_schema_io : bool,
        uris          : dict[ str, str ] | None,
        objects       : dict[ str, Any ] | None,
        **ioKwargs,
    ):
        self._postSlotsFromStateSchema( schema,
            schema.requiredInputs,
            suffix        = suffix,
            use_schema_io = use_schema_io,
            uris          = uris,
            objects       = objects,
            post_slot     = self.postInput,
            **ioKwargs,
        )

    def _postOutputsFromStateSchema(
        self,
        schema: StateSchema,
        *,
        suffix        : str,
        use_schema_io : bool,
        uris          : dict[ str, str ] | None,
        objects       : dict[ str, Any ] | None,
        **ioKwargs,
    ):
        self._postSlotsFromStateSchema( schema,
            schema.producesOutputs,
            suffix        = suffix,
            use_schema_io = use_schema_io,
            uris          = uris,
            objects       = objects,
            post_slot     = self.postOutput,
            **ioKwargs,
        )

    def ensureOutputSlots(
        self,
        schema: StateSchema,
        *,
        suffix        : str = DEFAULT_STATE_SLOT_EXTENSION,
        output_suffix : str | None = None,
        **ioKwargs,
    ):
        """Register output hub slots from *schema* that are not already present."""
        existing = set( self.outputs.getNames( ))
        missing  = [ name for name in schema.producesOutputs if name not in existing ]
        if not missing:
            return
        partial = StateSchema(
            requiredInputs  = [],
            producesOutputs = missing,
            ioBySlot        = schema.ioBySlot,
        )
        self._postOutputsFromStateSchema( partial,
            suffix        = output_suffix if output_suffix is not None else suffix,
            use_schema_io = output_suffix is None,
            uris          = None,
            objects       = None,
            **ioKwargs,
        )

    def postFromStateSchema(
        self,
        schema: StateSchema,
        *,
        suffix         : str = DEFAULT_STATE_SLOT_EXTENSION,
        input_suffix   : str | None = None,
        output_suffix  : str | None = None,
        input_uris     : dict[ str, str ] | None = None,
        output_uris    : dict[ str, str ] | None = None,
        input_objects  : dict[ str, Any ] | None = None,
        output_objects : dict[ str, Any ] | None = None,
        **ioKwargs,
    ):
        """
        Register input slots for ``schema.requiredInputs`` then output slots for
        ``schema.producesOutputs``.

        Filenames default to ``{slotName}.{extension}`` where ``extension`` comes
        from ``schema.ioBySlot`` (derived from each step's :class:`StepModel`
        ``ioDefs``). Pass ``input_suffix`` / ``output_suffix`` to force one
        extension for all slots on that side. Per-slot overrides:
        ``input_uris`` / ``output_uris``.

        ``suffix`` defaults to :data:`pyswark.workflow.step.model.DEFAULT_STATE_SLOT_EXTENSION`
        (same default as :class:`IODef.extension`).
        """
        in_suffix  = input_suffix if input_suffix is not None else suffix
        out_suffix = output_suffix if output_suffix is not None else suffix
        use_in_io  = input_suffix is None
        use_out_io = output_suffix is None
        self._postInputsFromStateSchema( schema,
            suffix        = in_suffix,
            use_schema_io = use_in_io,
            uris          = input_uris,
            objects       = input_objects,
            **ioKwargs,
        )
        self._postOutputsFromStateSchema( schema,
            suffix        = out_suffix,
            use_schema_io = use_out_io,
            uris          = output_uris,
            objects       = output_objects,
            **ioKwargs,
        )


class Frames( Simple ):
    """Frames container builder."""

    def postIo( self, uri, **ioKwargs ):
        self._postIo( uri, **ioKwargs )

    def postFrames( self, workflow ):
        for i in range( len( workflow.steps )):
            self.postIo( f"{i}.{DEFAULT_STATE_SLOT_EXTENSION}" )

    def ensureFrameSlots( self, workflow: WorkflowDefinition ) -> None:
        """Post any missing ``0..len(steps)-1`` frame Io hub slots."""
        steps = getattr( workflow, "steps", None )
        if not steps:
            return
        existing = set( self.getNames( ))
        for i in range( len( steps )):
            name = f"{i}.{DEFAULT_STATE_SLOT_EXTENSION}"
            if name not in existing:
                self.postIo( name )

    def asContainer( self ):
        return FramesContainer( path=self.path, ioHub=self.ioHub )


class Workflow( Simple ):
    """Workflow container builder with a nested state builder."""

    state: State | None = None

    def validate( self ):
        super().validate()
        self.validateContainerName([ "workflow", "state", "frames"])

        self._ensureChildren([ ( "state", "state.gluedbc" ),
            ( "frames", "frames.gluedbc" ),
    ])

        self.state = State( path=self.path / self.ioHub.acquire( "state" ).uri )

    def asContainer( self ):
        return WorkflowContainer( path=self.path, ioHub=self.ioHub )

    def postWorkflow( self, obj, **ioKwargs ):
        self.post( f"workflow.{DEFAULT_STATE_SLOT_EXTENSION}", obj=obj, **ioKwargs )

    def postInput( self, uri, obj=None, **ioKwargs ):
        self.state.postInput( uri, obj=obj, **ioKwargs )

    def postOutput( self, uri, obj=None, **ioKwargs ):
        self.state.postOutput( uri, obj=obj, **ioKwargs )

    def postFromStateSchema(
        self,
        workflow: WorkflowDefinition | None = None,
        *,
        schema: StateSchema | None = None,
        **kwargs,
    ):
        if schema is None:
            if workflow is None:
                raise TypeError( "postFromStateSchema requires workflow or schema=" )
            schema = workflow.getStateSchema()
        self.state.postFromStateSchema( schema, **kwargs )
