import ast
import inspect
import textwrap
from typing import Any, ClassVar

from pydantic import Field, field_validator

from pyswark.core.io import api
from pyswark.lib.pydantic import base


DEFAULT_STATE_SLOT_EXTENSION = "pjson"
"""Default filename extension segment for GlueDb state slots and frame indices (no leading dot; e.g. ``pjson`` → ``slot.pjson``)."""


class IODef( base.BaseModel ):
    """
    How a model input field or model output should be persisted in GlueDb state.

    Keys in :attr:`StepModel.ioDefs` are **model** input field names and
    ``execute()`` output keys; :class:`Workflow` maps those to state slot names
    for ``StateSchema.ioBySlot``.

    ``extension`` is the substring after the dot in the leaf basename (e.g.
    ``pjson`` for ``slot.pjson``). Default matches :data:`DEFAULT_STATE_SLOT_EXTENSION`.
    Leading dots are stripped if present.

    ``datahandler`` is passed to :func:`pyswark.core.io.api.read` /
    :func:`pyswark.core.io.api.write` when non-empty; otherwise the handler is
    guessed from the URI (see :mod:`pyswark.core.io.guess`).
    """

    extension   : str = DEFAULT_STATE_SLOT_EXTENSION
    datahandler : str = ""

    @field_validator( "extension", mode="after" ) 
    def _extension( cls, v: str ) -> str:
        s = ( v or "" ).lstrip( "." ).strip()
        return s if s else DEFAULT_STATE_SLOT_EXTENSION


class Return:

    def __init__( self, data: dict ):
        self.data = data

    def unpack( self ):
        return self.data


class StepModel( base.BaseModel ):
    """Base model used by steps.

    Default GlueDb state slot extension for this family of models matches
    :data:`~pyswark.workflow.step.model.DEFAULT_STATE_SLOT_EXTENSION` (see
    :attr:`defaultSlotExtension` and :class:`IODef`).
    """

    Return: ClassVar[ type ] = Return

    defaultSlotExtension: ClassVar[ str ] = DEFAULT_STATE_SLOT_EXTENSION

    frameCacheEnabled: ClassVar[ bool ] = True

    ioDefs: ClassVar[ dict[ str, IODef ] ] = {}

    executionContext: Any | None = Field(  # runtime-only; not part of schema
        default=None,
        exclude=True,
        repr=False,
    )

    @classmethod
    def getIoDefForModelKey( cls, model_key: str ) -> IODef:
        """Return persistence hints for a model input field or ``execute()`` output key."""
        return cls.ioDefs.get( model_key ) or IODef()

    def run( self ):
        out = self.execute()
        return out.unpack()

    def execute( self ):
        raise NotImplementedError

    @classmethod
    def getModelOutputs( cls ):
        """ parses the execute() method and returns the output keys """
        return ParseExecuteMethod( model=cls ).getKeys()


class ParseExecuteMethod( base.BaseModel ):
    """ 
    implement this class that parses the execute() method model class
    it regexes in the code string for the return statements
    if there are more than one return statement, it will raise an error
    otherwise regex for `return self.Return({...})` and look for the dict as a string
    once receivet it will get the 


    class ExampleModel( StepModel ):

        def execute( self ):
            ...
            # some logic
            ...
            return self.Return({'a': some_data_a, 'b': some_data_b, 'c': some_data_c})


    print( ExampleModel.getModelOutputs() )
    # Output: [ 'a', 'b', 'c' ]

    """
    model: type[ StepModel ]

    @staticmethod
    def _pythonUri( model: type[ StepModel ] | str ) -> str:
        if isinstance( model, str ):
            return model if model.startswith( "python:" ) else f"python://{model}"
        uri = model.getUri()
        return uri if uri.startswith( "python:" ) else f"python://{uri}"

    @field_validator( "model", mode="before" ) 
    def _model( cls, model: type[ StepModel ] | str ):
        if isinstance( model, str ):
            return api.read( ParseExecuteMethod._pythonUri( model ), datahandler="python" )
        return model

    def _resolveModelClass( self ) -> type[ StepModel ]:
        """Load model class from its python:// URI (reloads module from disk)."""
        return api.read( self._pythonUri( self.model ), datahandler="python" )

    def getSource( self ) -> str:
        """Return dedented source code for the model execute method.

        Inspect ``self.model`` directly rather than re-resolving via
        :meth:`_resolveModelClass`. For versioned families ``model.getUri()``
        returns the anchor's URI, so resolving through python:// would always
        parse the anchor's ``execute()`` and ignore output keys declared on
        the pinned version.
        """
        source = inspect.getsource( self.model.execute )
        return textwrap.dedent( source )

    def getReturnNodes( self ) -> list[ ast.Return ]:
        """Extract all return nodes from execute() source."""
        source = self.getSource()
        tree   = ast.parse( source )
        return [ node for node in ast.walk( tree ) if isinstance( node, ast.Return ) ]

    def getReturnDictNode( self ) -> ast.Dict:
        """
        Validate execute() has exactly one return and that it returns
        self.Return({...}), then return the dict AST node.
        """
        returns = self.getReturnNodes()
        if len( returns ) != 1:
            raise ValueError( "execute() must contain exactly one return statement" )

        return_value = returns[ 0 ].value
        if not isinstance( return_value, ast.Call ):
            raise ValueError( "execute() must return self.Return({...})" )
        if not isinstance( return_value.func, ast.Attribute ):
            raise ValueError( "execute() must return self.Return({...})" )
        if return_value.func.attr != "Return":
            raise ValueError( "execute() must return self.Return({...})" )
        if len( return_value.args ) != 1:
            raise ValueError( "self.Return(...) must receive exactly one positional arg" )

        dict_arg = return_value.args[ 0 ]
        if not isinstance( dict_arg, ast.Dict ):
            raise ValueError( "self.Return(...) must receive a dict literal" )
        return dict_arg

    def getKeys( self ) -> list[ str ]:
        """Return ordered output keys declared in self.Return({...})."""
        dict_node = self.getReturnDictNode()
        keys: list[ str ] = []
        for key in dict_node.keys:
            if not isinstance( key, ast.Constant ) or not isinstance( key.value, str ):
                raise ValueError( "Output keys in self.Return({...}) must be string literals" )
            keys.append( key.value )
        return keys
