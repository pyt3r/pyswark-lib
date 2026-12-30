"""
Workflow Step
=============

This module defines the step/frame mapping model used by workflow execution.

- `Step` declares model path plus state<->model input/output mappings.
- `StepFrame` is the executable frame boundary for one step index.
- `ModelFrame` resolves and runs the model with mapped inputs.

Together they transform external state names into model arguments, execute the
model, and remap model outputs back into workflow state names.
"""

from typing import Any, Dict

from pydantic import Field, field_validator, model_validator

from pyswark.core.models import collection, primitive
from pyswark.lib.locate import locate
from pyswark.lib.pydantic import base

from datetime import datetime, timezone

from pyswark.util import execution
from pyswark.util.log import logger
from pyswark.workflow.execution_context import PeerRef
from pyswark.workflow.executable.cache_catalog import input_signature_prefix, model_class_label
from pyswark.workflow.executable.execution_details import normalize_step_summary
from pyswark.workflow.step.model import IODef, StepModel
from pyswark.workflow.step.rename import isStateRenameModel


class Interface( base.BaseModel ):
    def getModelInputs( self, *a, **kw ):
        raise NotImplementedError

    def getModelOutputs( self, *a, **kw ):
        raise NotImplementedError


class Step( Interface ):
    """
    A single unit of work in a Workflow.

    A Step defines:

    - A model (class) to instantiate and run
    - Input mappings: state names -> model input names
    - Output mappings: model output names -> state names

    Parameters
    ----------
    model : str
        Fully-qualified Python path to the model class
        (e.g., ``"mymodule.MyModel"``).
    modelVersion : int or None, optional
        When the model class belongs to a registered version family
        (:class:`~pyswark.lib.pydantic.base.BaseModel` with ``__VERSION__``),
        selects the implementation version. ``None`` uses the anchor's
        default (latest registered version). Ignored for unversioned models.
    inputs : dict[str, str ]
        Mapping from state variable names to model input names.
        ``{state_name: model_input_name}``.
    outputs : dict[str, str ]
        Mapping from model output names to state variable names.
        ``{model_output_name: state_name}``.

    Example
    -------
    >>> step = Step(
    ...     model='mymodule.PreprocessModel',
    ...     inputs={'raw_data': 'data'},      # state 'raw_data' -> model 'data'
    ...     outputs={'processed': 'clean'}    # model 'processed' -> state 'clean'
    ... )
    """

    model         : str
    modelVersion  : int | None = None
    inputs        : Dict[ str, str ]
    outputs       : Dict[ str, str ]
    renameMapping    : Dict[ str, str ] | None = None
    renameIoByTarget : Dict[ str, IODef ] | None = None

    @field_validator( "model", mode="before" ) 
    def _model( cls, model: str ):
        return model if isinstance( model, str ) else model.getUri()

    def getModelVersionSignature( self ) -> tuple[ str, int | None ]:
        """
        Stable ``(model_uri, version)`` pair for workflow signatures (TODO-008).

        Versioned models use :meth:`~pyswark.lib.pydantic.base.BaseModel.getModelUri`;
        unversioned models use ``step.model`` with ``version=None``.
        """
        klass = _locateModelClass( self.model, require_step_model=False )
        if klass.isVersionedFamily():
            return klass.getModelUri(), self.modelVersion
        return self.model, None

    def createFrame( self, i ):
        return StepFrame( i=i, step=self )

    def getStepInputs( self ):
        return list( self.inputs.keys( ))

    def getModelInputs( self ):
        return list( self.inputs.values( ))

    def getModelOutputs( self ):
        return list( self.outputs.keys( ))

    def getStepOutputs( self ):
        return list( self.outputs.values( ))


class StepFrame( Interface ):
    """
    Public workflow executable frame.
    The `StepFrame` is the API-facing execution unit used by `Wexe`
    """

    i                     : str
    step                  : Step
    inputs                : list = Field( default_factory=list )
    outputs               : list = Field( default_factory=list )
    executionMetrics      : execution.ExecutionMetrics | None = None
    effectiveModelVersion : int | None = None

    @field_validator( "i", mode="before" ) 
    def _i( cls, i: str ):
        return i if isinstance( i, str ) else str( int( float( i )))

    @field_validator( "step", mode="before" ) 
    def _step_before( cls, step: Step ):
        return Step( **step ) if isinstance( step, dict ) else step

    @model_validator( mode="after" ) 
    def _after( self ):
        self.inputs = list( self.step.getStepInputs( ))
        self.outputs = list( self.step.getStepOutputs( ))
        return self

    def _resolveExecutionContext( self, executionContext=None ):
        if executionContext is not None:
            return executionContext
        return getattr( self, "_runtimeExecutionContext", None )

    def execute( self, state, executionContext=None ) -> tuple[ dict[ str, Any ] | None, Exception | None ]:
        """
        Execute this frame.

        Returns ``(outputs, error)``. On failure, ``outputs`` is ``None`` and
        ``executionMetrics`` still reflects timing/status; the caller should
        persist the frame then re-raise ``error``.
        """
        ctx = self._resolveExecutionContext( executionContext )

        def log_frame_summary( status, elapsedSeconds, peakMemoryGiB, error ):
            self.executionMetrics = execution.ExecutionMetrics(
                status         = status,
                elapsedSeconds = elapsedSeconds,
                peakMemoryGiB  = peakMemoryGiB,
                logs           = [],
            )
            if error is not None:
                logger.error( self._formatFrameError( error ))
            logger.info( self._getLogInfo( ))

        metrics, outputs, error = execution.measureExecution(
            lambda s: self._execute_frame( s, executionContext=ctx ),
            state,
            beforeCaptureEnd=log_frame_summary,
        )
        self.executionMetrics = metrics
        return outputs, error

    def executeWithCache(
        self,
        state,
        cacheCatalog,
        executor,
        *,
        consumeCache: bool = False,
        produceCache: bool = False,
        executionContext=None,
    ) -> tuple[ dict[ str, Any ] | None, Exception | None, Any | None ]:
        """
        Execute this frame, optionally reusing cached outputs keyed by :meth:`signature`.

        Returns ``(outputs, error, signature)``. *signature* is computed when
        *cacheCatalog* is set and either *consumeCache* or *produceCache* is true.

        *consumeCache* — may return cached outputs when *signature* is already in
        *cacheCatalog* (including together with *produceCache*).

        *produceCache* — does not disable hits; it only affects
        :meth:`cachePersistFutures` after a real :meth:`execute`. Cache hits skip
        cache production.
        """
        self._runtimeExecutionContext = executionContext
        try:
            signature = None
            cache_eligible = self._cacheEligible( executionContext )
            if cacheCatalog and ( consumeCache or produceCache ) and cache_eligible:
                signature = self.signature( state, executionContext=executionContext )
                if consumeCache and signature in cacheCatalog:
                    logger.info(
                        "Frame cache hit: reusing cached outputs (signature=%r)",
                        signature,
                    )
                    self.recordCacheHit()
                    outputs = cacheCatalog.extract( signature, executor )
                    return outputs, None, signature

            outputs, error = self.execute( state )
            return outputs, error, signature
        finally:
            self._runtimeExecutionContext = None

    def cachePersistFutures(
        self,
        outputs,
        signature,
        cacheCatalog,
        executor,
        *,
        produceCache: bool = False,
        error: Exception | None = None,
    ):
        """
        Futures to persist *outputs* under *signature* in *cacheCatalog*, if needed.

        Skips when *error* is set or *produceCache* is false. When producing,
        replaces an existing entry for the same *signature* (callers should pass
        ``produceCache=False`` after a cache hit).
        """
        if error is not None or not signature or not cacheCatalog or not produceCache:
            return []
        if signature in cacheCatalog:
            cacheCatalog.purgeSignature( signature )
        return cacheCatalog.postWithThreadPoolExecutor(
            { signature: outputs },
            executor,
            output_slot_uris={ signature: self.cacheOutputSlotUris() },
        )

    def cacheOutputSlotUris( self ) -> dict[ str, str ]:
        """GlueDb leaf URIs for this frame's state output slots (from ioDefs)."""
        uris: dict[ str, str ] = {}
        for model_key, state_name in self.step.outputs.items():
            if isStateRenameModel( self.step.model ) and self.step.renameIoByTarget:
                iodef = self.step.renameIoByTarget.get( model_key ) or IODef()
            else:
                klass = _locateModelClass( self.step.model )
                iodef = klass.getIoDefForModelKey( model_key )
            uris[ state_name ] = f"{state_name}.{iodef.extension}"
        return uris

    def recordCacheHit( self ):
        """Mark this frame as served from the frame cache (no step execution)."""
        message = (
            f"Frame cache hit: (i={self.i}, step={self._getStepName()}, "
            f"model={self._getModelName()}, modelVersion={self.step.modelVersion})"
        )
        logger.info( message )
        now = datetime.now( timezone.utc ).isoformat()
        self.executionMetrics = execution.ExecutionMetrics(
            status         = execution.ExecutionStatus.CACHE_HIT,
            elapsedSeconds = 0.0,
            peakMemoryGiB  = 0.0,
            logs           = [
                execution.ExecutionLogRecord(
                    timestamp = now,
                    level     = "INFO",
                    logger    = "pyswark",
                    message   = message,
                ),
            ],
            dateCompleted  = now,
        )

    def _execute_frame( self, state, executionContext=None ) -> dict[ str, Any ]:
        logger.info( self._getFrameStartLogInfo( ))
        return self._execute( state, executionContext=executionContext )

    def _execute( self, state, executionContext=None ) -> dict[ str, Any ]:
        """
        Execute the mapped state/model/state transformation.
        """
        inputs   = self.extractStepInputs( state )
        _inputs  = self.getModelInputs( inputs )
        _outputs = self.getModelOutputs( _inputs, executionContext=executionContext )
        outputs  = self.getStepOutputs( _outputs )
        return outputs

    def _peerDependencies( self ) -> list[ PeerRef ]:
        return _peerDependenciesForModel( self.step.model )

    def _cacheEligible( self, executionContext ) -> bool:
        klass = _locateModelClass( self.step.model )
        if not klass.frameCacheEnabled:
            return False
        if not self._peerDependencies():
            return True
        return executionContext is not None

    @staticmethod
    def _signatureForInput( value ):
        if isinstance( value, base.BaseModel ):
            return value.signature()
        if isinstance( value, primitive.Base ):
            return value.signature()
        if type( value ) in primitive.TYPES:
            return primitive.TYPES[ type( value )]( value ).signature()
        raise TypeError(
            f"step input must be a BaseModel or primitive for cache keys; got {type( value ).__name__}"
        )

    def signature( self, state, executionContext=None ):
        ctx    = self._resolveExecutionContext( executionContext )
        inputs = self.extractStepInputs( state )
        input_signatures = collection.Dict({
            name: self._signatureForInput( value )
            for name, value in inputs.items()
        })
        model_uri, version = self.step.getModelVersionSignature()
        base_sig = (
            model_class_label( model_uri ),
            version,
            input_signature_prefix( input_signatures.signature( )),
        )
        peers = self._peerDependencies()
        if not peers or ctx is None:
            return base_sig
        peer_signatures = collection.Dict({
            f"{peer.executableId or peer.group}:{peer.stateSlot}": ctx.peerStateSignature( peer )
            for peer in peers
        })
        return base_sig + ( input_signature_prefix( peer_signatures.signature( )), )

    def extractStepInputs( self, state ):
        return { i: state.extract( i ) for i in self.inputs }

    def getModelInputs( self, inputs ):
        return self._rename( inputs, self.step.inputs )

    def getModelOutputs( self, inputs, executionContext=None ):
        modelFrame = ModelFrame.createFromStep( self.step )
        outputs    = modelFrame.execute( inputs, executionContext=executionContext )
        self.effectiveModelVersion = modelFrame.effectiveModelVersion
        return outputs

    def getStepOutputs( self, outputs ):
        return self._rename( outputs, self.step.outputs )

    def _rename( self, data, mapping ):
        assert len( data ) == len( mapping ), "data and names must have the same length"
        return { new: data[ old ] for old, new in mapping.items() }

    def _getFrameStartLogInfo( self ) -> str:
        return (
            f"Frame execution starting: (i={self.i}, step={self._getStepName()}, "
            f"model={self._getModelName()}, modelVersion={self.step.modelVersion})"
        )

    @staticmethod
    def _formatFrameError( error: Exception ) -> str:
        return f"Frame execution failed: {type(error).__name__}: {error}"

    def _getLogInfo( self ):
        summary = self.getExecutionSummary()
        msg     = (
            "Frame executed with status={status} [ elapsedSeconds={elapsedSeconds}, peakMemoryGiB={peakMemoryGiB} ]: "
            "(i={i}, step={step}, model={model}, modelVersion={modelVersion}, "
            "effectiveModelVersion={effectiveModelVersion})"
        )
        return msg.format_map( summary )

    def getExecutionSummary( self ):
        metrics = self.executionMetrics
        summary = {
            "i"                     : self.i,
            "step"                  : self._getStepName(),
            "model"                 : self._getModelName(),
            "modelVersion"          : self.step.modelVersion,
            "effectiveModelVersion" : self.effectiveModelVersion,
        }
        if metrics is None:
            return {
                **summary,
                "status"         : None,
                "cacheHit"       : None,
                "elapsedSeconds" : None,
                "peakMemoryGiB"  : None,
                "logLineCount"   : 0,
                "dateCompleted"  : None,
            }
        return normalize_step_summary({
            **summary,
            "status"         : metrics.status,
            "elapsedSeconds" : metrics.elapsedSeconds,
            "peakMemoryGiB"  : metrics.peakMemoryGiB,
            "logLineCount"   : len( metrics.logs ),
            "dateCompleted"  : metrics.dateCompleted,
        })

    def _getStepName( self ):
        return type( self.step ).__name__

    def _getModelName( self ) -> str:
        """Last segment of a dotted path (e.g. ``pkg.mod.MyClass`` -> ``MyClass``)."""
        name = self.step.model
        if not name:
            return name
        return name.rsplit( ".", 1 )[ -1 ]

class ModelFrame( Interface ):
    """
    Internal persistence/mapping representation of a frame.

    This private model is responsible for mapping between public frame state
    attributes and persistence model attributes used by container backends.
    """

    model                 : str
    modelVersion          : int | None = None
    inputs                : list = Field( default_factory=list )
    outputs               : list = Field( default_factory=list )
    renameMapping         : dict[ str, str ] | None = None
    effectiveModelVersion : int | None = None
    executionContext      : Any | None = None

    @classmethod
    def createFromStep( cls, step ):
        inputs  = list( step.getModelInputs( ))
        outputs = list( step.getModelOutputs( ))
        return cls(
            model         = step.model,
            modelVersion  = step.modelVersion,
            inputs        = inputs,
            outputs       = outputs,
            renameMapping = step.renameMapping,
        )

    def execute( self, inputs, executionContext=None ):
        self.executionContext = executionContext
        inputs  = self.getModelInputs( inputs )
        outputs = self.getModelOutputs( inputs )
        return outputs

    def getModelInputs( self, inputs ):
        return { i: inputs[ i ] for i in self.inputs }

    def getModelOutputs( self, inputs ):
        from pyswark.workflow.step.rename import isStateRenameModel

        if isStateRenameModel( self.model ):
            if not self.renameMapping:
                raise ValueError( "StateRenameModel step requires renameMapping" )
            return {
                tgt: inputs[ src ]
                for src, tgt in self.renameMapping.items()
            }

        Model            = self._getModelClass()
        construct_kwargs = {
            k: v.value if isinstance( v, primitive.Base ) else v
            for k, v in inputs.items()
        }
        if self.modelVersion is not None:
            construct_kwargs[ "version" ] = self.modelVersion
        if self.executionContext is not None:
            construct_kwargs[ "executionContext" ] = self.executionContext
        model = Model( **construct_kwargs )
        self.effectiveModelVersion = getattr( model, "version", None )
        outputs = model.run()
        return { i: outputs[ i ] for i in self.outputs }

    def _getModelClass( self ):
        klass = _locateModelClass( self.model )
        if self.modelVersion is not None:
            if not klass.isVersionedFamily():
                raise ValueError( f"model {self.model!r} does not support modelVersion={self.modelVersion}"
                )
            return klass.getImplementationClass( self.modelVersion )
        return klass


def _locateModelClass( model: str, *, require_step_model: bool = True ) -> type:
    try:
        klass = locate( model )
    except LookupError:
        klass = None
    if not klass:
        raise ValueError( f"could not locate model {model}" )
    if require_step_model and not issubclass( klass, StepModel ):
        raise ValueError( f"model {model} must be a StepModel" )
    return klass


def _peerDependenciesForModel( model: str ) -> list[ PeerRef ]:
    return []
