"""
Step models used by workflow unit tests (not production apps).
"""

from pyswark.lib.pydantic import base

from pyswark.util.log import logger
from pyswark.workflow.step.model import StepModel


class ModelD( base.BaseModel ):
    d: int


class RaisingStepModel( StepModel ):
    a : dict
    b : dict

    def execute( self ):
        logger.info( "raising" )
        raise ValueError( "boom" )
        return self.Return({ "c": ModelD( d=0 ) })
