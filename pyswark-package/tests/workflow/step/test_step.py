import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from typing import ClassVar
from unittest.mock import patch

from pydantic import Field

from pyswark.core.models import primitive
from pyswark.lib.pydantic import base

from pyswark.util.execution import ExecutionMetrics, ExecutionStatus, measureExecution
from pyswark.workflow.executable.cache_catalog import (
    INPUT_SIGNATURE_PREFIX_LEN,
    CacheCatalogInterface,
    cache_entry_name,
    model_class_label,
    signature_model_uri,
)
from pyswark.workflow.state import State
from pyswark.workflow.step import ModelFrame, Step, StepFrame
from pyswark.workflow.step.model import IODef, StepModel
from pyswark.workflow.test_support import RaisingStepModel


class AddModel( StepModel ):
    a: int
    b: int

    def execute( self ):
        return self.Return({ "c": self.a + self.b })


class ModelD( base.BaseModel ):
    d: int


class ModelInput( base.BaseModel ):
    key: str
    v: int


class SignatureAddModel( StepModel ):
    a: ModelInput
    b: ModelInput

    def execute( self ):
        return self.Return({ "c": ModelD( d=self.a.v + self.b.v ) })


class HtmlOutModel( StepModel ):
    uri: str

    ioDefs: ClassVar[ dict[ str, IODef ] ] = {
        "html": IODef( extension="html" ),
    }

    def execute( self ):
        return self.Return({ "html": "<html></html>" })


class DictCacheCatalog( CacheCatalogInterface ):
    backend : dict = Field( default_factory=dict, exclude=True, repr=False )

    def __contains__( self, signature ):
        return signature in self.backend

    def extract( self, signature, executor ):
        return self.backend[ signature ]

    def postWithThreadPoolExecutor( self, payload, executor, *, output_slot_uris=None ):
        futures = []
        for signature, outputs in payload.items():
            futures.append( executor.submit( self._post, signature, outputs ))
        return futures

    def _post( self, signature, outputs ):
        self.backend[ signature ] = outputs

    def purgeIndividual( self, name ) -> int:
        if name not in self.backend:
            return 0
        del self.backend[ name ]
        return 1

    def purgeGroup( self, group=None ) -> int:
        from pyswark.workflow.executable.cache_catalog import cache_entry_name, names_matching_group

        keys = list( self.backend )
        hub_names = { cache_entry_name( k ): k for k in keys if isinstance( k, tuple ) }
        if group is None:
            matched = keys
        else:
            matched = [
                hub_names[ n ]
                for n in names_matching_group( hub_names.keys(), group )
                if n in hub_names
            ]
        for key in matched:
            del self.backend[ key ]
        return len( matched )

    def purgeForModel( self, model ) -> int:
        from pyswark.workflow.executable.cache_catalog import signature_matches_model

        keys = [ k for k in self.backend if signature_matches_model( k, model )]
        for key in keys:
            del self.backend[ key ]
        return len( keys )

    def purgeSignature( self, signature ) -> bool:
        if signature not in self.backend:
            return False
        del self.backend[ signature ]
        return True


class _VersionedPayload( base.BaseModel ):
    __MODEL_URI__ = "tests.workflow.step.test_step.VersionedAnchor"
    a: int
    b: int


class VersionedAnchor( _VersionedPayload, StepModel ):
    __VERSION__ = 0

    def execute( self ):
        return self.Return({ "c": self.a + self.b, "tag": "v0" })


class VersionedV1( _VersionedPayload, StepModel ):
    __VERSION__ = 1

    def execute( self ):
        return self.Return({ "c": self.a + self.b, "tag": "v1" })


class VersionedV2( VersionedAnchor ):
    __VERSION__ = 2

    def execute( self ):
        return self.Return({ "c": self.a + self.b, "tag": "v2" })


class TestStep( unittest.TestCase ):
    def setUp( self ):
        self.step = Step(
            model=AddModel,
            inputs={ "external.a": "a", "external.b": "b" },
            outputs={ "c": "external.c" },
        )

    def test_step_mappings_are_exposed( self ):
        self.assertListEqual( self.step.getStepInputs(), [ "external.a", "external.b"])
        self.assertListEqual( self.step.getModelInputs(), [ "a", "b"])
        self.assertListEqual( self.step.getModelOutputs(), [ "c"])
        self.assertListEqual( self.step.getStepOutputs(), [ "external.c"])

    def test_createFrame_populates_io_names( self ):
        frame = self.step.createFrame( i="3" )
        self.assertIsInstance( frame, StepFrame )
        self.assertEqual( frame.i, "3" )
        self.assertListEqual( frame.inputs, [ "external.a", "external.b"])
        self.assertListEqual( frame.outputs, [ "external.c"])


class TestStepFrame( unittest.TestCase ):
    def setUp( self ):
        self.step = Step(
            model=AddModel,
            inputs={ "external.a": "a", "external.b": "b" },
            outputs={ "c": "external.c" },
        )
        self.frame = self.step.createFrame( i="0" )

    def test_execute_maps_state_to_model_and_back( self ):
        state = State( backend={ "external.a": 10, "external.b": 20 })
        outputs, error = self.frame.execute( state )
        self.assertIsNone( error )
        self.assertEqual( outputs, { "external.c": 30 })

    def test_execute_unwraps_primitive_state_inputs( self ):
        state = State( backend={
            "external.a": primitive.Int( 10 ),
            "external.b": primitive.Int( 20 ),
        })
        outputs, error = self.frame.execute( state )
        self.assertIsNone( error )
        self.assertEqual( outputs, { "external.c": 30 })

    def test_execute_tracks_execution_metrics( self ):
        state = State( backend={ "external.a": 10, "external.b": 20 })
        self.frame.execute( state )

        self.assertIsNotNone( self.frame.executionMetrics )
        self.assertGreaterEqual( self.frame.executionMetrics.elapsedSeconds, 0.0 )
        self.assertGreaterEqual( self.frame.executionMetrics.peakMemoryGiB, 0.0 )

    def test_execute_persists_frame_summary_in_logs( self ):
        state = State( backend={ "external.a": 10, "external.b": 20 })
        self.frame.execute( state )

        messages = [ r.message for r in self.frame.executionMetrics.logs ]
        self.assertEqual( messages[ 0 ],
            "Frame execution starting: (i=0, step=Step, model=AddModel, modelVersion=None)",
        )
        self.assertTrue( messages[ -1 ].startswith( "Frame executed with status=SUCCESS" ))
        self.assertFalse( any( "Frame execution failed:" in m for m in messages ))

    def test_execute_captures_runtime_error_in_logs( self ):
        step  = Step(
            model=RaisingStepModel,
            inputs={ "external.a": "a", "external.b": "b" },
            outputs={ "c": "external.c" },
        )
        frame = step.createFrame( i="0" )
        state = State( backend={ "external.a": { "v": 1 }, "external.b": { "v": 2 } })

        outputs, error = frame.execute( state )

        self.assertIsNone( outputs )
        self.assertIsInstance( error, ValueError )
        messages = [ r.message for r in frame.executionMetrics.logs ]
        self.assertIn( "Frame execution failed: ValueError: boom", messages )
        error_records = [ r for r in frame.executionMetrics.logs
            if r.message.startswith( "Frame execution failed:" )
        ]
        self.assertEqual( len( error_records ), 1 )
        self.assertEqual( error_records[ 0 ].level, "ERROR" )

    def test_get_execution_summary_matches_frame_after_execute( self ):
        state = State( backend={ "external.a": 10, "external.b": 20 })
        self.frame.execute( state )
        summary = self.frame.getExecutionSummary()

        self.assertEqual( set( summary.keys( )),
            { 
                "i", "step", "model", "modelVersion", "effectiveModelVersion",
                "status", "cacheHit", "elapsedSeconds", "peakMemoryGiB", "logLineCount",
                "dateCompleted",
            },
        )
        self.assertFalse( summary[ "cacheHit" ])
        self.assertEqual( summary[ "i" ], "0" )
        self.assertEqual( summary[ "step" ], "Step" )
        self.assertEqual( summary[ "model" ], "AddModel" )
        self.assertIsNone( summary[ "modelVersion" ])
        self.assertIsNone( summary[ "effectiveModelVersion" ])
        self.assertEqual( summary[ "status" ], ExecutionStatus.SUCCESS )
        self.assertEqual( summary[ "elapsedSeconds" ], self.frame.executionMetrics.elapsedSeconds )
        self.assertEqual( summary[ "peakMemoryGiB" ], self.frame.executionMetrics.peakMemoryGiB )
        self.assertEqual( summary[ "dateCompleted" ], self.frame.executionMetrics.dateCompleted )
        self.assertIsInstance( summary[ "dateCompleted" ], str )

    def test_rename_raises_on_length_mismatch( self ):
        with self.assertRaises( AssertionError ):
            self.frame._rename({ "external.a": 1 }, { "external.a": "a", "external.b": "b" })


class TestExecutionUtility( unittest.TestCase ):
    def test_measureExecution_returns_metrics_and_result( self ):
        # Allocate enough that peak delta survives ``peakMemoryGiB`` rounding to
        # three decimals (small lists round to 0.0 GiB).
        n = 6 * 1024 * 1024

        def allocate():
            data = bytearray( n )
            return len( data )

        metrics, result, error = measureExecution( allocate )

        self.assertIsNone( error )
        self.assertEqual( result, n )
        self.assertIsInstance( metrics, ExecutionMetrics )
        self.assertEqual( metrics.status, ExecutionStatus.SUCCESS )
        self.assertGreaterEqual( metrics.elapsedSeconds, 0.0 )
        self.assertGreater( metrics.peakMemoryGiB, 0.0 )

    def test_measureExecution_returns_fail_metrics_and_error( self ):
        def boom():
            raise ValueError( "boom" )

        metrics, result, error = measureExecution( boom )

        self.assertIsInstance( error, ValueError )
        self.assertIsNone( result )
        self.assertEqual( metrics.status, ExecutionStatus.FAIL )
        self.assertGreaterEqual( metrics.elapsedSeconds, 0.0 )


class TestModelFrame( unittest.TestCase ):
    def setUp( self ):
        self.step = Step(
            model=AddModel,
            inputs={ "external.a": "a", "external.b": "b" },
            outputs={ "c": "external.c" },
        )

    def test_createFromStep_uses_model_names( self ):
        model_frame = ModelFrame.createFromStep( self.step )
        self.assertEqual( model_frame.model, self.step.model )
        self.assertListEqual( model_frame.inputs, [ "a", "b"])
        self.assertListEqual( model_frame.outputs, [ "c"])

    def test_execute_filters_to_declared_outputs( self ):
        model_frame = ModelFrame.createFromStep( self.step )
        result = model_frame.execute({ "a": 2, "b": 4 })
        self.assertEqual( result, { "c": 6 })

    def test_execute_unwraps_primitive_inputs( self ):
        model_frame = ModelFrame.createFromStep( self.step )
        result = model_frame.execute({
            "a": primitive.Int( 10 ),
            "b": primitive.Int( 20 ),
        })
        self.assertEqual( result, { "c": 30 })


class TestStepModelVersion( unittest.TestCase ):
    _ANCHOR_PATH = f"{VersionedAnchor.__module__}.{VersionedAnchor.__qualname__}"

    def _step( self, **kwargs ):
        return Step(
            model=self._ANCHOR_PATH,
            inputs={ "external.a": "a", "external.b": "b" },
            outputs={ "c": "external.c", "tag": "external.tag" },
            **kwargs,
        )

    def test_step_model_version_round_trip_json( self ):
        step = self._step()
        restored = Step( **json.loads( step.model_dump_json( )))
        self.assertIsNone( restored.modelVersion )

    def test_get_model_version_signature_versioned( self ):
        step = self._step(
            modelVersion=1 )
        self.assertEqual( step.getModelVersionSignature(),
            ( VersionedAnchor.getModelUri(), 1 ),
        )

    def test_get_model_version_signature_unversioned( self ):
        step = Step(
            model=AddModel,
            inputs={ "external.a": "a" },
            outputs={ "c": "external.c" },
        )
        self.assertEqual( step.getModelVersionSignature(), ( step.model, None ))

    def test_model_version_pin_v1( self ):
        frame = self._step( modelVersion=1 ).createFrame( i="0" )
        state = State( backend={ "external.a": 1, "external.b": 2 })
        outputs, error = frame.execute( state )
        self.assertIsNone( error )
        self.assertEqual( outputs[ "external.c" ], 3 )
        self.assertEqual( outputs[ "external.tag" ], "v1" )
        self.assertEqual( frame.effectiveModelVersion, 1 )

    def test_model_version_pin_v0( self ):
        frame = self._step( modelVersion=0 ).createFrame( i="0" )
        state = State( backend={ "external.a": 1, "external.b": 2 })
        outputs, error = frame.execute( state )
        self.assertIsNone( error )
        self.assertEqual( outputs[ "external.tag" ], "v0" )
        self.assertEqual( frame.effectiveModelVersion, 0 )

    def test_model_version_none_uses_latest( self ):
        frame = self._step().createFrame( i="0" )
        state = State( backend={ "external.a": 1, "external.b": 2 })
        outputs, error = frame.execute( state )
        self.assertIsNone( error )
        self.assertEqual( outputs[ "external.tag" ], "v2" )
        self.assertEqual( frame.effectiveModelVersion, 2 )

    def test_model_version_on_unversioned_model_raises( self ):
        step = Step(
            model=AddModel,
            modelVersion=1,
            inputs={ "external.a": "a", "external.b": "b" },
            outputs={ "c": "external.c" },
        )
        frame = step.createFrame( i="0" )
        state = State( backend={ "external.a": 1, "external.b": 2 })
        outputs, error = frame.execute( state )
        self.assertIsNone( outputs )
        self.assertIsInstance( error, ValueError )
        self.assertIn( "modelVersion=1", str( error ))

    def test_frame_logs_include_model_version( self ):
        frame = self._step( modelVersion=1 ).createFrame( i="0" )
        state = State( backend={ "external.a": 1, "external.b": 2 })
        frame.execute( state )
        messages = [ r.message for r in frame.executionMetrics.logs ]
        self.assertIn( "modelVersion=1", messages[ 0 ])
        self.assertIn( "effectiveModelVersion=1", messages[ -1 ])


class TestStepFrameSignature( unittest.TestCase ):
    def _frame( self, *, modelVersion=None ):
        step = Step(
            model=AddModel,
            modelVersion=modelVersion,
            inputs={ "external.a": "a", "external.b": "b" },
            outputs={ "c": "external.c" },
        )
        return step.createFrame( i="0" )

    def test_signature_is_stable_for_same_inputs( self ):
        frame = self._frame()
        state = State( backend={
            "external.a": _VersionedPayload( a=1, b=2 ),
            "external.b": _VersionedPayload( a=3, b=4 ),
        })
        self.assertEqual( frame.signature( state ), frame.signature( state ))

    def test_signature_uses_model_class_and_input_prefix( self ):
        frame = self._frame()
        state = State( backend={
            "external.a": _VersionedPayload( a=1, b=2 ),
            "external.b": _VersionedPayload( a=3, b=4 ),
        })
        sig = frame.signature( state )
        self.assertEqual( sig[ 0 ], model_class_label( AddModel.getUri( )))
        self.assertIsNone( sig[ 1 ])
        self.assertEqual( len( sig[ 2 ]), INPUT_SIGNATURE_PREFIX_LEN )
        self.assertEqual( cache_entry_name( sig ), f"{sig[ 0 ]}-0-{sig[ 2 ]}" )

    def test_signature_changes_when_model_version_changes( self ):
        step_v_none = Step(
            model=TestStepModelVersion._ANCHOR_PATH,
            modelVersion=None,
            inputs={ "external.a": "a", "external.b": "b" },
            outputs={ "c": "external.c", "tag": "external.tag" },
        )
        step_v_one = Step(
            model=TestStepModelVersion._ANCHOR_PATH,
            modelVersion=1,
            inputs={ "external.a": "a", "external.b": "b" },
            outputs={ "c": "external.c", "tag": "external.tag" },
        )
        state = State( backend={
            "external.a": _VersionedPayload( a=1, b=2 ),
            "external.b": _VersionedPayload( a=3, b=4 ),
        })
        no_version = step_v_none.createFrame( i="0" ).signature( state )
        with_version = step_v_one.createFrame( i="0" ).signature( state )
        self.assertNotEqual( no_version, with_version )

    def test_signature_changes_when_inputs_change( self ):
        frame = self._frame()
        state_1 = State( backend={
            "external.a": _VersionedPayload( a=1, b=2 ),
            "external.b": _VersionedPayload( a=3, b=4 ),
        })
        state_2 = State( backend={
            "external.a": _VersionedPayload( a=99, b=2 ),
            "external.b": _VersionedPayload( a=3, b=4 ),
        })
        self.assertNotEqual( frame.signature( state_1 ), frame.signature( state_2 ))

    def test_signature_requires_signature_capable_inputs( self ):
        frame = self._frame()
        state = State( backend={
            "external.a": { "not": "inferrable" },
            "external.b": _VersionedPayload( a=3, b=4 ),
        })
        with self.assertRaisesRegex( TypeError, "primitive" ):
            frame.signature( state )


class TestStepFrameCacheOutputSlotUris( unittest.TestCase ):
    def test_cache_output_slot_uris_from_io_defs( self ):
        step = Step(
            model=HtmlOutModel,
            inputs={ "uri": "uri" },
            outputs={ "html": "html" },
        )
        frame = step.createFrame( i="0" )
        self.assertEqual( frame.cacheOutputSlotUris(), { "html": "html.html" })


class TestStepFrameCache( unittest.TestCase ):
    def setUp( self ):
        self.step = Step(
            model=SignatureAddModel,
            inputs={ "external.a": "a", "external.b": "b" },
            outputs={ "c": "external.c" },
        )
        self.frame = self.step.createFrame( i="0" )
        self.state  = State( backend={
            "external.a": ModelInput( key="a", v=11 ),
            "external.b": ModelInput( key="b", v=7 ),
        })
        self.cache    = DictCacheCatalog()
        self.executor = ThreadPoolExecutor( max_workers=2 )

    def tearDown( self ):
        self.executor.shutdown( wait=True )

    def test_execute_with_cache_miss_executes_and_persist_writes( self ):
        outputs, error, signature = self.frame.executeWithCache(
            self.state,
            self.cache,
            self.executor,
            consumeCache=True,
            produceCache=True,
        )
        self.assertIsNone( error )
        self.assertEqual( outputs[ "external.c" ].d, 18 )
        self.assertIsNotNone( signature )
        self.assertEqual( self.frame.executionMetrics.status, ExecutionStatus.SUCCESS )

        futures = self.frame.cachePersistFutures(
            outputs,
            signature,
            self.cache,
            self.executor,
            produceCache=True,
        )
        for future in futures:
            future.result()
        self.assertEqual( len( self.cache.backend ), 1 )
        self.assertEqual( list( self.cache.backend.values())[ 0 ][ "external.c" ].d, 18 )

    def test_execute_with_cache_hit_skips_execute( self ):
        outputs, error, signature = self.frame.executeWithCache(
            self.state,
            self.cache,
            self.executor,
            consumeCache=True,
            produceCache=True,
        )
        for future in self.frame.cachePersistFutures(
            outputs, signature, self.cache, self.executor, produceCache=True,
        ):
            future.result()

        with patch.object( StepFrame, "execute", side_effect=RuntimeError( "should not execute" )):
            hit_outputs, hit_error, hit_sig = self.frame.executeWithCache(
                self.state,
                self.cache,
                self.executor,
                consumeCache=True,
            )

        self.assertIsNone( hit_error )
        self.assertEqual( hit_outputs[ "external.c" ].d, 18 )
        self.assertEqual( signature, hit_sig )
        self.assertEqual( self.frame.executionMetrics.status, ExecutionStatus.CACHE_HIT )

    def test_execute_with_produce_only_runs_and_persists( self ):
        """``produceCache`` without ``consumeCache``: full execute, still update cache."""
        call_count   = 0
        real_execute = StepFrame.execute

        def tracking_execute( self, state ):
            nonlocal call_count
            call_count += 1
            return real_execute( self, state )

        with patch.object( StepFrame, "execute", tracking_execute ):
            outputs, error, signature = self.frame.executeWithCache(
                self.state,
                self.cache,
                self.executor,
                produceCache=True,
            )
        self.assertIsNone( error )
        self.assertIsNotNone( signature )
        self.assertEqual( call_count, 1 )
        self.assertEqual( self.frame.executionMetrics.status, ExecutionStatus.SUCCESS )

        for future in self.frame.cachePersistFutures(
            outputs,
            signature,
            self.cache,
            self.executor,
            produceCache=True,
        ):
            future.result()
        self.assertIn( signature, self.cache.backend )

    def test_both_flags_cache_hit_when_signature_unchanged( self ):
        outputs, error, signature = self.frame.executeWithCache(
            self.state,
            self.cache,
            self.executor,
            consumeCache=True,
            produceCache=True,
        )
        for future in self.frame.cachePersistFutures(
            outputs, signature, self.cache, self.executor, produceCache=True,
        ):
            future.result()

        frame2 = self.step.createFrame( i="0" )
        with patch.object( StepFrame, "execute", side_effect=RuntimeError( "should not execute" )):
            hit_outputs, hit_error, hit_sig = frame2.executeWithCache(
                self.state,
                self.cache,
                self.executor,
                consumeCache=True,
                produceCache=True,
            )

        self.assertIsNone( hit_error )
        self.assertEqual( hit_outputs[ "external.c" ].d, 18 )
        self.assertEqual( signature, hit_sig )
        self.assertEqual( frame2.executionMetrics.status, ExecutionStatus.CACHE_HIT )

    def test_both_flags_overwrites_cache_after_execute_on_miss( self ):
        call_count   = 0
        real_execute = StepFrame.execute

        def tracking_execute( self, state ):
            nonlocal call_count
            call_count += 1
            return real_execute( self, state )

        with patch.object( StepFrame, "execute", tracking_execute ):
            outputs, error, signature = self.frame.executeWithCache(
                self.state,
                self.cache,
                self.executor,
                consumeCache=True,
                produceCache=True,
            )
        self.assertEqual( call_count, 1 )
        for future in self.frame.cachePersistFutures(
            outputs,
            signature,
            self.cache,
            self.executor,
            produceCache=True,
        ):
            future.result()
        self.assertIn( signature, self.cache.backend )

        new_outputs = { "external.c": ModelD( d=99 )}
        for future in self.frame.cachePersistFutures(
            new_outputs,
            signature,
            self.cache,
            self.executor,
            produceCache=True,
        ):
            future.result()
        self.assertEqual( self.cache.backend[ signature ][ "external.c" ].d, 99 )

    def test_cache_persist_skips_when_error( self ):
        _, _, signature = self.frame.executeWithCache(
            self.state,
            self.cache,
            self.executor,
            consumeCache=True,
            produceCache=True,
        )
        futures = self.frame.cachePersistFutures(
            None,
            signature,
            self.cache,
            self.executor,
            error=ValueError( "boom" ),
        )
        self.assertEqual( futures, [])
        self.assertEqual( len( self.cache.backend ), 0 )

    def test_cache_persist_produce_purges_existing_entry( self ):
        outputs, error, signature = self.frame.executeWithCache(
            self.state,
            self.cache,
            self.executor,
            consumeCache=True,
            produceCache=True,
        )
        for future in self.frame.cachePersistFutures(
            outputs, signature, self.cache, self.executor, produceCache=True,
        ):
            future.result()
        self.assertEqual( len( self.cache.backend ), 1 )

        new_outputs = { "external.c": ModelD( d=99 )}
        futures     = self.frame.cachePersistFutures(
            new_outputs,
            signature,
            self.cache,
            self.executor,
            produceCache=True,
        )
        for future in futures:
            future.result()
        self.assertEqual( self.cache.backend[ signature ][ "external.c" ].d, 99 )

    def test_dict_cache_catalog_purge_for_model( self ):
        outputs, error, signature = self.frame.executeWithCache(
            self.state,
            self.cache,
            self.executor,
            consumeCache=True,
            produceCache=True,
        )
        self.assertIsNone( error )
        for future in self.frame.cachePersistFutures(
            outputs, signature, self.cache, self.executor, produceCache=True,
        ):
            future.result()
        self.assertEqual( len( self.cache.backend ), 1 )
        self.assertEqual( self.cache.purgeForModel( SignatureAddModel ), 1 )
        self.assertEqual( len( self.cache.backend ), 0 )


if __name__ == "__main__":
    unittest.main()
