from typing import ClassVar
import unittest

from pyswark.lib.pydantic import ser_des

from pyswark.workflow.state import State
from pyswark.workflow.step import Step
from pyswark.workflow.step.model import IODef
from pyswark.workflow.step.model import StepModel
from pyswark.workflow.workflow import StateSchema, Workflow


class AddModel( StepModel ):
    a: int
    b: int

    def execute( self ):
        return self.Return({ "c": self.a + self.b })


class DoubleModel( StepModel ):
    c: int

    def execute( self ):
        return self.Return({ "d": self.c * 2 })


class IoTaggedModel( StepModel ):
    x: int

    ioDefs: ClassVar[ dict[ str, IODef ] ] = { 
        "x": IODef( extension="csv" ),
        "y": IODef( extension="yaml" ),
    }

    def execute( self ):
        return self.Return({ "y": self.x })


class _VersionedOutputsPayload( StepModel ):
    __MODEL_URI__ = "tests.workflow.test_workflow.VersionedOutputsAnchor"
    a: int
    b: int


class VersionedOutputsAnchor( _VersionedOutputsPayload ):
    __VERSION__ = 0

    ioDefs: ClassVar[ dict[ str, IODef ] ] = { 
        "a": IODef( extension="pjson" ),
        "b": IODef( extension="pjson" ),
        "c": IODef( extension="pjson" ),
    }

    def execute( self ):
        return self.Return({ "c": self.a + self.b })


class VersionedOutputsV1( _VersionedOutputsPayload ):
    __VERSION__ = 1

    ioDefs: ClassVar[ dict[ str, IODef ] ] = { 
        "a"     : IODef( extension="pjson" ),
        "b"     : IODef( extension="pjson" ),
        "c"     : IODef( extension="pjson" ),
        "extra" : IODef( extension="html" ),
    }

    def execute( self ):
        return self.Return({ "c": self.a + self.b, "extra": "x" })


class TestWorkflow( unittest.TestCase ):
    def setUp( self ):
        self.step0 = Step(
            model=AddModel,
            inputs={ "external.a": "a", "external.b": "b" },
            outputs={ "c": "external.c" },
        )
        self.workflow = Workflow(
            steps=[ self.step0])

    def test_steps_accepts_single_step_or_list( self ):
        workflow_single = Workflow(
            steps=self.step0 )
        workflow_list = Workflow(
            steps=[ self.step0])

        self.assertEqual( len( workflow_single.steps ), 1 )
        self.assertEqual( len( workflow_list.steps ), 1 )
        self.assertIsInstance( workflow_single.steps[ 0 ], Step )
        self.assertIsInstance( workflow_list.steps[ 0 ], Step )

    def test_addStep_appends_step( self ):
        step1 = Step(
            model=AddModel,
            inputs={ "external.x": "a", "external.y": "b" },
            outputs={ "c": "external.z" },
        )
        self.workflow.addStep( step1 )
        self.assertEqual( len( self.workflow.steps ), 2 )
        self.assertIs( self.workflow.steps[ -1 ], step1 )

    def test_addStep_accepts_dict( self ):
        step_dict = { 
            "model": AddModel,
            "inputs": { "external.x": "a", "external.y": "b" },
            "outputs": { "c": "external.z" },
        }
        self.workflow.addStep( step_dict )
        self.assertIsInstance( self.workflow.steps[ -1 ], Step )

    def test_getStateSchema_returns_state_schema( self ):
        schema = self.workflow.getStateSchema()
        self.assertIsInstance( schema, StateSchema )
        self.assertEqual( schema.requiredInputs, [ "external.a", "external.b"])
        self.assertEqual( schema.producesOutputs, [ "external.c"])
        self.assertEqual( schema.ioBySlot[ "external.a" ].extension, "pjson" )
        self.assertEqual( schema.ioBySlot[ "external.c" ].extension, "pjson" )

    def test_get_state_schema_io_by_slot_from_io_defs( self ):
        workflow = Workflow(
                    steps=[ Step(
                    model=IoTaggedModel,
                    inputs={ "state_x": "x" },
                    outputs={ "y": "state_y" },
                ),
        ])
        schema = workflow.getStateSchema()
        self.assertEqual( schema.requiredInputs, [ "state_x"])
        self.assertEqual( schema.producesOutputs, [ "state_y"])
        self.assertEqual( schema.ioBySlot[ "state_x" ].extension, "csv" )
        self.assertEqual( schema.ioBySlot[ "state_y" ].extension, "yaml" )

    def test_state_schema_toJson_round_trip( self ):
        schema = self.workflow.getStateSchema()
        self.assertEqual( ser_des.fromJson( schema.toJson( )), schema )

    def test_getStateSchema_excludes_upstream_dependencies( self ):
        workflow = Workflow(
                    steps=[ Step(
                    model=AddModel,
                    inputs={ "external.a": "a", "external.b": "b" },
                    outputs={ "c": "shared.c" },
                ),
                Step(
                    model=DoubleModel,
                    inputs={ "shared.c": "c" },
                    outputs={ "d": "external.d" },
                ),
        ])
        schema = workflow.getStateSchema()
        self.assertEqual( schema.requiredInputs, [ "external.a", "external.b"])
        self.assertEqual( schema.producesOutputs, [ "shared.c", "external.d"])

    def test_stateSchema_validate_raises_for_missing_inputs( self ):
        schema = self.workflow.getStateSchema()
        with self.assertRaises( ValueError ):
            schema.validate( State( backend={ "external.a": 1 }))

    def test_reduceState_filters_to_required_inputs( self ):
        state = State( backend={ "external.a": 1, "external.b": 2, "external.c": 999 }, mutable=True )
        reduced = self.workflow.reduceState( state )
        self.assertEqual( reduced.backend, { "external.a": 1, "external.b": 2 })

    def test_validate_raises_when_step_outputs_do_not_match_model_outputs( self ):
        workflow = Workflow(
                    steps=[ Step(
                    model=AddModel,
                    inputs={ "external.a": "a", "external.b": "b" },
                    outputs={ "wrong": "external.c" },
                )
        ])
        with self.assertRaises( ValueError ) as ctx:
            workflow.validate( State( backend={ "external.a": 1, "external.b": 2 }))
        self.assertIn( "outputs mismatch", str( ctx.exception ))

    def test_ser_des( self ):
        ser = self.workflow.toJson()
        des = ser_des.fromJson( ser )
        self.assertEqual( des, self.workflow )


class TestWorkflowVersionedOutputs( unittest.TestCase ):
    """Workflow validation must resolve ``Step.modelVersion`` to the pinned impl class."""

    _ANCHOR_PATH = f"{VersionedOutputsAnchor.__module__}.{VersionedOutputsAnchor.__qualname__}"

    def _state( self ):
        return State( backend={ "external.a": 1, "external.b": 2 })

    def test_validate_accepts_versioned_outputs_when_model_version_pinned( self ):
        workflow = Workflow( steps=[ Step(
            model        = self._ANCHOR_PATH,
            modelVersion = 1,
            inputs       = { "external.a": "a", "external.b": "b" },
            outputs      = { "c": "external.c", "extra": "external.extra" },
        ) ])
        workflow.validate( self._state( ))

    def test_validate_raises_when_version_pin_outputs_mismatch( self ):
        workflow = Workflow( steps=[ Step(
            model        = self._ANCHOR_PATH,
            modelVersion = 0,
            inputs       = { "external.a": "a", "external.b": "b" },
            outputs      = { "c": "external.c", "extra": "external.extra" },
        ) ])
        with self.assertRaises( ValueError ) as ctx:
            workflow.validate( self._state( ))
        self.assertIn( "outputs mismatch", str( ctx.exception ))

    def test_state_schema_iodefs_use_pinned_version( self ):
        workflow = Workflow( steps=[ Step(
            model        = self._ANCHOR_PATH,
            modelVersion = 1,
            inputs       = { "external.a": "a", "external.b": "b" },
            outputs      = { "c": "external.c", "extra": "external.extra" },
        ) ])
        schema = workflow.getStateSchema()
        self.assertEqual( schema.ioBySlot[ "external.extra" ].extension, "html" )
