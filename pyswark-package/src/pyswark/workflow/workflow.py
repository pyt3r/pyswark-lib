from __future__ import annotations

"""
Workflow Orchestration
======================

This module defines the lightweight `Workflow` orchestration model used by
executables. A `Workflow` owns ordered `Step` definitions and provides:

- step normalization/validation
- frame creation per step index
- schema hooks (`getStateSchema` → `requiredInputs` / `producesOutputs` / `ioBySlot`, `validate`, `reduceState`)

Execution statefulness is intentionally minimal here; runtime execution is
handled by executable/container layers.
"""

from pydantic import Field, field_validator

from pyswark.lib.locate import locate
from pyswark.lib.pydantic import base

from pyswark.workflow.graph import (
    StateDependencyMatrix,
    WorkflowGraphSpec,
    buildGraphSpec,
    buildStateDependencyMatrix,
)
from pyswark.workflow.result_view import PreviewResultView, ResultView, TableResultView, WorkflowResultView
from pyswark.workflow.step import Step
from pyswark.workflow.step.model import IODef, StepModel
from pyswark.workflow.step.rename import buildStateRenameStep, isStateRenameModel


class Workflow( base.BaseModel ):
    steps : list[ Step ]

    @field_validator( 'steps', mode='before' ) 
    def _steps_before( cls, steps: list[ Step ]):
        steps = steps if isinstance( steps, list ) else [ steps ]
        return [ cls._step_before( step ) for step in steps ]
        
    @staticmethod
    def _step_before( step: Step ):
        return Step( **step ) if isinstance( step, dict ) else step

    def _getStepModelClass( self, idx: int ) -> type[ StepModel ]:
        step       = self.steps[ idx ]
        try:
            modelKlass = locate( step.model )
        except LookupError:
            modelKlass = None
        if not modelKlass:
            raise ValueError( f"step[ {idx} ] model could not be located: {step.model}" )
        if not issubclass( modelKlass, StepModel ):
            raise ValueError( f"step[ {idx} ] model {step.model} must be a StepModel" )
        if step.modelVersion is not None:
            if not modelKlass.isVersionedFamily():
                raise ValueError( f"step[ {idx} ] model {step.model!r} does not support modelVersion={step.modelVersion}" )
            return modelKlass.getImplementationClass( step.modelVersion )
        return modelKlass

    def _ioDefForRequiredState( self, state_name: str ) -> IODef:
        for idx, step in enumerate( self.steps ):
            if state_name in step.inputs:
                klass     = self._getStepModelClass( idx )
                model_key = step.inputs[ state_name ]
                return klass.getIoDefForModelKey( model_key )
        raise ValueError( f"no step lists state {state_name!r} as an input" )

    def _ioDefForProducedState( self, state_name: str ) -> IODef:
        for idx, step in enumerate( self.steps ):
            for model_key, st in step.outputs.items():
                if st == state_name:
                    if isStateRenameModel( step.model ) and step.renameIoByTarget:
                        iodef = step.renameIoByTarget.get( model_key )
                        if iodef is not None:
                            return iodef
                    klass = self._getStepModelClass( idx )
                    return klass.getIoDefForModelKey( model_key )
        raise ValueError( f"no step writes state {state_name!r}" )

    def validate( self, stateContainer ):
        """ gets schema and validates the state has all required inputs based on the schema """
        self._validate_step_model_outputs()
        schema = self.getStateSchema()
        schema.validate( stateContainer )

    def _validate_step_model_outputs( self ):
        """Validate each step output mapping keys align with model-declared outputs."""
        for idx, step in enumerate( self.steps ):
            if isStateRenameModel( step.model ):
                if not step.renameMapping:
                    raise ValueError( f"step[ {idx} ] StateRenameModel requires renameMapping" )
                expected   = list( step.renameMapping.values( ))
                configured = list( step.getModelOutputs( ))
                if set( configured ) != set( expected ):
                    raise ValueError( f"step[ {idx} ] rename outputs mismatch: "
                        f"step outputs={configured}, renameMapping values={expected}"
                    )
                continue
            modelKlass = self._getStepModelClass( idx )
            expected   = list( modelKlass.getModelOutputs( ))
            configured = list( step.getModelOutputs( ))
            if set( configured ) != set( expected ):
                raise ValueError( f"step[ {idx} ] outputs mismatch for model {step.model}: "
                    f"step outputs={configured}, model outputs={expected}"
                )

    def getStateSchema( self ):
        """
        Dynamically derive required external state inputs from step dependencies.

        For each step in order, any step input not already produced by an
        upstream step output is a required workflow input. All step output slot
        names are collected in step order (first occurrence) as producesOutputs.
        """
        produced        : set[ str ] = set()
        required        : list[ str ] = []
        producesOutputs : list[ str ] = []
        ioBySlot        : dict[ str, IODef ] = {}

        for step in self.steps:
            for name in step.getStepInputs():
                if name not in produced and name not in required:
                    required.append( name )
            for name in step.getStepOutputs():
                if name not in produced:
                    producesOutputs.append( name )
            produced.update( step.getStepOutputs( ))

        for name in required:
            ioBySlot[ name ] = self._ioDefForRequiredState( name )
        for name in producesOutputs:
            ioBySlot[ name ] = self._ioDefForProducedState( name )

        return StateSchema(
            requiredInputs  = required,
            producesOutputs = producesOutputs,
            ioBySlot        = ioBySlot,
        )

    def reduceState( self, state ):
        """ reduces the state to only the inputs that are required based on the schema """
        schema = self.getStateSchema()
        return schema.reduce( state )

    def createFrame( self, i ):
        idx  = int( i )
        step = self.steps[ idx ]
        return step.createFrame( i )

    def addStep( self, step: Step ):
        """
        Add a step to the workflow.

        Parameters
        ----------
        step : Step or dict
            A Step instance or dictionary with step configuration.
        """
        step = self._step_before( step )
        self.steps.append( step )

    def appendWorkflow(
        self,
        other: Workflow,
        mapping: dict[ str, str ] | None = None,
    ) -> Workflow:
        """
        Concatenate *other* after this workflow with an optional rename bridge.

        When the right workflow requires external inputs under different slot
        names than the left workflow produces, a :class:`~pyswark.workflow.step.rename.StateRenameModel`
        step is inserted between the segments. Same-name handoffs omit the bridge.

        Parameters
        ----------
        other
            Workflow to run after this one.
        mapping
            Optional ``{source_slot: target_slot}`` for renamed handoffs. When
            omitted, only same-name slots from the left ``producesOutputs`` list
            satisfy the right workflow's required inputs.

        Returns
        -------
        Workflow
            New workflow instance; does not mutate ``self`` or *other*.
        """
        bridge_mapping = resolveAppendMapping( self, other, mapping )
        steps          = list( self.steps )
        if bridge_mapping:
            left_schema = self.getStateSchema()
            io_by_target = {
                tgt: left_schema.ioBySlot[ src ]
                for src, tgt in bridge_mapping.items()
                if src in left_schema.ioBySlot
            }
            steps.append( buildStateRenameStep( bridge_mapping, io_by_target=io_by_target ))
        steps.extend( other.steps )
        return Workflow( steps=steps )

    def getGraphSpec( self ) -> WorkflowGraphSpec:
        """Graph specification with step, state, and start nodes (multi-LOD)."""
        return buildGraphSpec( self )

    def getStateDependencyMatrix( self ) -> StateDependencyMatrix:
        """Transitive matrix: row slot production depends on column slot consumption."""
        return buildStateDependencyMatrix( self )

    def toDot( self ) -> str:
        """Graphviz DOT export of :meth:`getGraphSpec`."""
        return self.getGraphSpec().toDot()

    def getResultViews( self ) -> list[ ResultView ]:
        """Tabs that should be rendered for this workflow.

        Default returns :class:`PreviewResultView` (file preview pane),
        :class:`TableResultView` (sub-tabs over tabular state slots) and
        :class:`WorkflowResultView` (graph, dependencies, step table, frame
        logs). Subclasses extend by composing on top of the defaults rather
        than re-listing them::

            def getResultViews( self ) -> list[ ResultView ]:
                return super().getResultViews() + [
                    ResultView( id="extra", label="Extra", kind="state_slot", stateSlot="..." ),
                ]

        Ids must be unique within the returned list.
        """
        return [ PreviewResultView(), TableResultView(), WorkflowResultView() ]


def resolveAppendMapping(
    left: Workflow,
    right: Workflow,
    mapping: dict[ str, str ] | None = None,
) -> dict[ str, str ]:
    """
    Resolve bridge-only rename entries for appending *right* after *left*.

    Returns ``{source_slot: target_slot}`` entries needed when the right
    workflow's required inputs are not already produced under the same name.
    """
    left_produced = set( left.getStateSchema().producesOutputs )
    needed        = right.getStateSchema().requiredInputs
    explicit      = mapping or {}
    target_to_source: dict[ str, str ] = {}
    for source, target in explicit.items():
        if target in target_to_source and target_to_source[ target ] != source:
            raise ValueError(
                f"append mapping maps multiple sources to target {target!r}: "
                f"{target_to_source[ target ]!r} and {source!r}",
            )
        target_to_source[ target ] = source

    bridge: dict[ str, str ] = {}
    missing: list[ str ]       = []
    for target in needed:
        if target in left_produced:
            continue
        source = target_to_source.get( target )
        if source is None:
            missing.append( target )
            continue
        if source not in left_produced:
            raise ValueError(
                f"append mapping source {source!r} is not produced by the left workflow; "
                f"producesOutputs={sorted( left_produced )}",
            )
        bridge[ source ] = target

    if missing:
        raise ValueError(
            f"append requires mapping for right-workflow inputs not produced by name: {missing}",
        )
    return bridge


class StateSchema( base.BaseModel ):
    requiredInputs  : list[ str ] = []
    producesOutputs : list[ str ] = []
    ioBySlot        : dict[ str, IODef ] = Field( default_factory=dict )

    def validate( self, state ):
        """ validates the state has all required inputs based on the schema """
        names   = set( self._getNames( state ))
        missing = [ name for name in self.requiredInputs if name not in names ]
        if missing:
            raise ValueError( f"state is missing required inputs: {missing}" )

    def reduce( self, state ):
        """ reduces the state to only the inputs that are required based on the schema """
        names = self.requiredInputs
        if hasattr( state, "filter" ):
            return state.filter( names )

        if isinstance( state, dict ):
            return { name: state[ name ] for name in names if name in state }

        raise TypeError( "state must provide filter() or be a dict" )

    def _getNames( self, state ) -> list[ str ]:
        if hasattr( state, "inputs" ) and hasattr( state.inputs, "getNames" ):
            return list( state.inputs.getNames( ))
        if hasattr( state, "getNames" ):
            return list( state.getNames( ))
        if hasattr( state, "backend" ) and isinstance( state.backend, dict ):
            return list( state.backend.keys( ))
        if isinstance( state, dict ):
            return list( state.keys( ))
        raise TypeError( "state must provide getNames(), inputs.getNames(), or dict-like backend" )

