"""
In-memory workflow state interfaces.

This module provides the runtime state abstractions used by workflow execution:

- `Interface`: common state API (`extract`, `post`, `delete`) plus helpers for
  filtering/renaming state views.
- `State`: dictionary-backed state with optional mutability guards.
- `StateWithGlueDb`: GlueDb-backed state adapter for persisted model objects.
- `StateFromContainer`: lazy state view over a workflow :class:`StateContainer`.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from pyswark.core.models import wrap
from pyswark.lib.pydantic import base

from pyswark.gluedb import db


class Interface( base.BaseModel ):
    backend : dict = Field( default_factory=dict )
    mutable : bool = False
    
    @classmethod
    def create( cls, backend=None, **kw ):
        """ creates a state from a backend """
        return cls( backend, **kw )

    def __init__( self, backend=None, **kw ):
        super().__init__( backend=backend or {}, **kw )

    def extract( self, name: str ):
        """ extracts the data from the state """

    def post( self, data: Any, name: str ):
        """ posts the data into the state """

    def delete( self, name: str ):
        """ deletes the data from the state """

    def getNames( self ) -> list[ str ]:
        """Return sorted state slot names."""

    def __contains__( self, *a, **kw ):
        """ checks if the state contains the data """
        return super().__contains__( *a, **kw )

    def filter( self, names: list[ str ]):
        """ filters the state to only the given names """
        data = { name: self.backend.get( name ) for name in names }
        return self._createState( data )

    def rename( self, mapping: dict[ str, str ]):
        """ renames the state """
        data = { new: self.backend.get( old ) for old, new in mapping.items() }
        return self._createState( data )

    def _createState( self, data ):
        """ creates a state from a backend """
        backend = self._createBackend( data )
        return self.create( backend, mutable=self.mutable )

    def _createBackend( self, data ):
        """ creates a state from a backend """
        klass = self.backend.__class__
        return klass( data )


class State( Interface ):

    def extract( self, name: str ):
        return self.backend[ name ]
    
    def post( self, data: Any, name: str ):
        """
        posts the data into the state.
        If the state is immutable, the data is validated to ensure that it does not contain any keys that are already in the state.
        """
        if not self.mutable:
            if name in self.backend:
                raise ValueError( f"Cannot mutate key: {name}" )

        self.backend[ name ] = data

    def delete( self, name: str ):
        """ deletes the data from the state """
        del self.backend[ name ]

    def getNames( self ) -> list[ str ]:
        return sorted( self.backend )


class StateWithGlueDb( Interface ):
    backend : db.Db = Field( default_factory=dict )

    def __init__( self, backend=None, **kw ):
        backend = backend or {}
        isDict  = isinstance( backend, dict )
        super().__init__( backend=db.Db() if isDict else backend, **kw )
        if isDict:
            [ self.post( v, name=k ) for k, v in backend.items() ]

    def extract( self, name: str ):
        return self.backend.extract( name )
    
    def post( self, data: Any, name: str ):

        if not isinstance( data, BaseModel ):
            data = wrap( data )

        if name in self and self.mutable:
            self.backend.put( data, name=name )
        else:
            self.backend.post( data, name=name )

    def delete( self, name: str ):
        """ deletes the data from the state """
        self.backend.delete( name )

    def getNames( self ) -> list[ str ]:
        return sorted( self.backend.names())

    def __contains__( self, name: str ):
        """ checks if the state contains the data """
        return name in self.backend


class StateFromContainer( Interface ):
    """
    Lazy workflow state backed by a persisted :class:`~pyswark.workflow.container.state.StateContainer`.

    The workflow ``StateContainer`` is stored as :attr:`backend` (same pattern as
    :class:`StateWithGlueDb` holding a GlueDb catalog). Unlike
    :meth:`~pyswark.workflow.executable.executable.Executable.extractState`, slot
    values are read from disk only when :meth:`extract` is called.
    """

    model_config = ConfigDict( arbitrary_types_allowed=True )

    backend    : Any = Field( exclude=True, repr=False )
    slot_names : list[ str ] | None = Field( default=None, exclude=True, repr=False )

    def __init__(
        self,
        container,
        *,
        names: list[ str ] | None = None,
        mutable: bool = False,
    ):
        super().__init__( backend=container, mutable=mutable, slot_names=names )

    def extract( self, name: str ):
        return self.backend.extract( name )

    def post( self, data: Any, name: str ):
        self.backend.post( data, name )

    def delete( self, name: str ):
        raise NotImplementedError(
            "StateFromContainer does not support delete; use the state container directly"
        )

    def getNames( self ) -> list[ str ]:
        names = self.slot_names if self.slot_names is not None else self.backend.names()
        return sorted( names )

    def __contains__( self, name: str ):
        if self.slot_names is not None:
            return name in self.slot_names
        return name in self.backend

    def filter( self, names: list[ str ]):
        allowed = set( self.getNames( ))
        return StateFromContainer(
            self.backend,
            names=[ name for name in names if name in allowed ],
            mutable=self.mutable,
        )

    def rename( self, mapping: dict[ str, str ]):
        data = {
            new: self.extract( old )
            for old, new in mapping.items()
            if old in self
        }
        return State( data, mutable=self.mutable )

    def _createBackend( self, data ):
        raise NotImplementedError( "StateFromContainer cannot copy backend data" )
