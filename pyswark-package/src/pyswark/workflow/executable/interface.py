"""
Workflow executable interface.

``Interface`` defines the public entry point ``run()`` for driving a persisted
workflow container; concrete implementations implement ``execute()``.
"""

from pyswark.lib.pydantic import base


class Interface( base.BaseModel ):
    """Contract for workflow executable runtimes."""

    def run( self, cacheCatalog=None, consumeCache=False, produceCache=False, executionContext=None ):
        """Run the full workflow (delegates to :meth:`execute`)."""
        return self.execute(
            cacheCatalog,
            consumeCache,
            produceCache,
            executionContext=executionContext,
        )

    def execute( self, cacheCatalog, consumeCache, produceCache=False, executionContext=None ):
        raise NotImplementedError