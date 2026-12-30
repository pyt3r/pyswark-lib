"""
Frames container specialization for workflow step frames.

`FramesContainer` is the dedicated container type for persisted workflow frames.
It extends `SimpleContainer` with frame-specific naming helpers so frame slot
creation and lookup do not need to be reimplemented by workflow runtime code.
"""

from concurrent.futures import wait

import pandas

from pyswark.gluedb.container.simple import SimpleContainer
from pyswark.util.execution import ExecutionStatus
from pyswark.workflow.step.model import DEFAULT_STATE_SLOT_EXTENSION
from pyswark.workflow.executable.execution_details import (
    DETAILS_FILENAME,
    is_complete_from_details,
    is_successful_from_details,
    read_details,
)


class FramesContainer( SimpleContainer ):
    """Container for workflow frames persisted as ``<index>.pjson`` slots."""

    _OVERWRITE = True

    def ensure_frame_slots( self, workflow ) -> None:
        """Add a slot for each step of *workflow* that has none."""
        steps = getattr( workflow, "steps", None ) or []
        self._ensure( f"{i}.{DEFAULT_STATE_SLOT_EXTENSION}" for i in range( len( steps )))

    def getSortedFrameNames( self ):
        return sorted( self.names(), key=lambda n: int( float( n )))

    def extract( self, i ):
        return super().extract( self._getString( i ))

    def post( self, obj, name ):
        super().post( obj, self._getString( name ))

    def slot_path( self, name ):
        return super().slot_path( self._getString( name ))

    def __contains__( self, name ):
        try:
            return super().__contains__( self._getString( name ))
        except ( TypeError, ValueError ):
            return False

    def postFrame( self, frame ):
        self.post( frame, name=frame.i )

    def _getString( self, i ):
        return str( int( float( i )))

    def getFrameIndices( self ):
        return [ int( float( n )) for n in self.getSortedFrameNames() ]


    def getAttemptedNames( self ):
        """Hub frame slots with a persisted ``<index>.pjson`` artifact on disk."""
        return [ n for n in self.getSortedFrameNames() if self._hasFrameArtifact( n ) ]

    def _hasFrameArtifact( self, name ):
        return self.slot_path( name ).exists()

    def getSucceededNames( self ):
        """Attempted frame slots whose persisted record is ``SUCCESS``."""
        succeeded = []
        for name in self.getAttemptedNames():
            frame   = self.extract( name )
            metrics = frame.executionMetrics
            if metrics is not None and metrics.status in (
                ExecutionStatus.SUCCESS,
                ExecutionStatus.CACHE_HIT,
            ):
                succeeded.append( name )
        return succeeded

    def getLastAttempted( self ):
        names = self.getAttemptedNames()
        return self.extract( names[ -1 ]) if names else None

    def isComplete( self ):
        """Every workflow step has a row in sibling ``.details.pjson`` with a non-null status."""
        details = self._readDetails()
        if details is None:
            return False
        return is_complete_from_details( details )

    def isSuccessful( self ):
        """Complete run where every step in ``.details.pjson`` succeeded."""
        details = self._readDetails()
        if details is None:
            return False
        return is_successful_from_details( details )

    def _readDetails( self ):
        """Load sibling ``.details.pjson`` at the workflow container root."""
        return read_details( self.path.parent / DETAILS_FILENAME )

    def getExecutionSummary( self, executor=None ):
        if executor:
            return self._getExecutionSummary( executor )

        with self.getThreadPoolExecutor() as executor:
            return self._getExecutionSummary( executor )

    def _getExecutionSummary( self, executor ):
        from pyswark.workflow.executable.execution_details import DETAIL_COLUMNS

        futures = [ executor.submit( self.extract, n ) for n in self.getAttemptedNames() ]
        wait( futures )
        records = [ future.result().getExecutionSummary() for future in futures ]
        if not records:
            return pandas.DataFrame( columns=DETAIL_COLUMNS )
        df = pandas.DataFrame( records )
        return df[ DETAIL_COLUMNS ]
