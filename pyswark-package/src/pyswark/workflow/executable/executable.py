from __future__ import annotations


"""
Workflow executable runtime.

`Executable` wraps a `WorkflowContainer` with runtime orchestration. It
validates the persisted workflow/state layout, exposes accessor helpers for the
underlying workflow/state/frame containers, then loads input values
(optionally in parallel), constructs and executes step frames, updates
in-memory state, and persists outputs/frames back through container-backed
services.
"""
from concurrent.futures import wait
from pathlib import Path

from pydantic import ConfigDict, Field, field_validator, model_validator

from pyswark.util.execution import ExecutionStatus
from pyswark.workflow.container.workflow import WorkflowContainer
from pyswark.workflow.execution_context import ExecutionContext
from pyswark.workflow.executable.execution_details import (
    DETAILS_FILENAME,
    build_skeleton,
    update_row,
    write_details,
)
from pyswark.workflow.executable.record import ExecutableRecord
from pyswark.workflow.executable.interface import Interface
from pyswark.workflow.state import State, StateFromContainer
from pyswark.workflow.workflow import Workflow


def _frame_used_cache( frame ) -> bool:
    metrics = frame.executionMetrics
    return metrics is not None and metrics.status == ExecutionStatus.CACHE_HIT


def _state_output_artifact_path( outputs_container, name: str ) -> Path:
    io_model = outputs_container.ioHub.get_model( name )
    return outputs_container.path / io_model.uri


class Executable( Interface ):
    """Runtime wrapper around a persisted workflow container tree."""

    model_config = ConfigDict( arbitrary_types_allowed=True )

    path              : str | Path
    workflowContainer : WorkflowContainer | None = Field( default=None, exclude=True, repr=False )
    executionContext  : ExecutionContext | None = Field( default=None, exclude=True, repr=False )

    @field_validator( "path", mode="before" ) 
    def _path( cls, path ):
        return Path( path ) if isinstance( path, str ) else path

    @model_validator( mode="after" ) 
    def _after( self ):
        if self.workflowContainer is None:
            self.workflowContainer = WorkflowContainer( path=self.path )
        self._validate_workflow_state( self.getWorkflow(), self.getStateContainer( ))
        return self

    @classmethod
    def fromRecord( cls, record: ExecutableRecord, *, arenaRoot: str | Path ) -> Executable:
        """Hydrate from an :class:`ExecutableRecord` and arena root path."""
        path = Path( arenaRoot ) / record.containerUri
        return cls( path=path )

    def toRecord( self, *, executableId: str, app: str, arenaRoot: str | Path ) -> ExecutableRecord:
        """Build a registration record with *containerUri* relative to *arenaRoot*."""
        root          = Path( arenaRoot )
        container_uri = Path( self.path ).resolve().relative_to( root.resolve( )).as_posix()
        return ExecutableRecord(
            executableId = executableId,
            app          = app,
            containerUri = container_uri,
        )

    @staticmethod
    def _validate_workflow_state( workflow: Workflow, stateContainer ):
        workflow.validate( stateContainer )

    def _getThreadPoolExecutor( self ):
        return self.workflowContainer.getThreadPoolExecutor()
        
    def execute( self, cacheCatalog, consumeCache, produceCache=False, executionContext=None ):
        workflow        = self.getWorkflow()
        framesContainer = self.getFramesContainer()
        details         = build_skeleton( workflow )
        details_path    = Path( self.path ) / DETAILS_FILENAME
        if executionContext is not None:
            self.executionContext = executionContext

        try:
            with self._getThreadPoolExecutor() as executor:
                state = self._extractState( executor )

                for i in framesContainer.getFrameIndices():

                    frame = workflow.createFrame( i )

                    outputs, error, signature = frame.executeWithCache(
                        state,
                        cacheCatalog,
                        executor,
                        consumeCache=consumeCache,
                        produceCache=produceCache,
                        executionContext=self.executionContext,
                    )

                    self._persist(
                        error,
                        frame,
                        outputs,
                        signature,
                        cacheCatalog,
                        executor,
                        produceCache=produceCache,
                    )
                    update_row( details, frame.getExecutionSummary( ))
                    if error is not None:
                        raise error
                    self._updateState( state, outputs )
        finally:
            try:
                write_details( details_path, details )
            except Exception:
                pass

        return self

    def extractFrameAndState( self, i ):
        frame = self.getFramesContainer().extract( i )
        state = self.extractState( names=frame.inputs + frame.outputs )
        return frame, state

    def extractState( self, names=None ):
        """
        Eagerly load state slots into an in-memory :class:`~pyswark.workflow.state.State`.

        Uses parallel reads across *names* (default: all input and output slots).
        """
        container = self.getStateContainer()

        with self._getThreadPoolExecutor() as executor:
            state = self._extractState( executor, container, names )

        return state

    def acquireState( self, names=None ) -> StateFromContainer:
        """
        Return lazy state over the workflow state container.

        Slots are read from disk only when :meth:`~pyswark.workflow.state.Interface.extract`
        is called (same usage as :class:`~pyswark.workflow.state.StateWithGlueDb`, but
        backed by the executable's persisted ``state.gluedbc`` tree).
        """
        return StateFromContainer( self.getStateContainer(), names=names )

    def _extractState( self, executor, container=None, names=None ):
        container = container or self.getStateContainer().inputs
        names     = names or container.getNames()
        futures   = { n: executor.submit( container.extract, n ) for n in names }
        wait( futures.values( ))
        return State({ n: futures[ n ].result() for n in names })

    @staticmethod
    def _updateState( state, outputs ):
        for name, output in outputs.items():
            state.post( output, name=name )
        return state

    def _persist_state_output_futures( self, frame, outputs, executor ):
        """
        Persist step outputs into workflow state.

        On cache hits, only write slots whose artifact file is still missing so a
        new executable container is populated without ``CannotOverwrite`` on reruns.
        """
        if not outputs:
            return []
        if _frame_used_cache( frame ):
            container = self.getStateContainer().outputs
            outputs   = {
                name: obj
                for name, obj in outputs.items()
                if name in container.getNames()
                and not _state_output_artifact_path( container, name ).exists()
            }
            if not outputs:
                return []
        return self.getStateContainer().postWithThreadPoolExecutor( outputs, executor )

    def _persist(
        self,
        error,
        frame,
        outputs,
        signature,
        cacheCatalog,
        executor,
        *,
        produceCache=False,
    ):
        persist_produce = produceCache and not _frame_used_cache( frame )
        futures = frame.cachePersistFutures(
            outputs,
            signature,
            cacheCatalog,
            executor,
            produceCache=persist_produce,
            error=error,
        )
        futures += self.getFramesContainer().postWithThreadPoolExecutor({ frame.i: frame }, executor )
        if error is None:
            futures += self._persist_state_output_futures( frame, outputs, executor )
        wait( futures )
        for future in futures:
            future.result()

    def getDetails( self, *, executor=None ):
        if executor is None:
            with self._getThreadPoolExecutor() as managed_executor:
                return self._getDetails( managed_executor )
        return self._getDetails( executor )

    def _getDetails( self, executor ):
        return self.getFramesContainer().getExecutionSummary( executor )

    def getWorkflow( self ):
        return self.workflowContainer.workflow

    def getStateContainer( self ):
        return self.workflowContainer.stateContainer

    def getFramesContainer( self ):
        return self.workflowContainer.framesContainer

    def tearDown( self ):
        self.workflowContainer.tearDown()

    def tree( self ):
        self.workflowContainer.tree()
