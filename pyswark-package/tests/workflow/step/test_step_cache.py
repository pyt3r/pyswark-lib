from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest
from pyswark.util.execution import ExecutionStatus
from pyswark.workflow.state import State
from pyswark.workflow.step import Step, StepFrame

from workflow.helpers import DictCacheCatalog
from workflow.step.helpers import ModelD, ModelInput, SignatureAddModel


@pytest.fixture
def cache_setup():
    step = Step(
        model=SignatureAddModel,
        inputs={"external.a": "a", "external.b": "b"},
        outputs={"c": "external.c"},
    )
    frame = step.createFrame(i="0")
    state = State(
        backend={
            "external.a": ModelInput(key="a", v=11),
            "external.b": ModelInput(key="b", v=7),
        }
    )
    cache = DictCacheCatalog()
    with ThreadPoolExecutor(max_workers=2) as executor:
        yield step, frame, state, cache, executor


def _persist(frame, outputs, signature, cache, executor):
    for future in frame.cachePersistFutures(
        outputs,
        signature,
        cache,
        executor,
        produceCache=True,
    ):
        future.result()


def test_execute_with_cache_miss_executes_and_persist_writes(cache_setup):
    _, frame, state, cache, executor = cache_setup

    outputs, error, signature = frame.executeWithCache(
        state,
        cache,
        executor,
        consumeCache=True,
        produceCache=True,
    )

    assert error is None
    assert outputs["external.c"].d == 18
    assert signature is not None
    assert frame.executionMetrics.status == ExecutionStatus.SUCCESS

    _persist(frame, outputs, signature, cache, executor)
    assert len(cache.backend) == 1
    assert list(cache.backend.values())[0]["external.c"].d == 18


def test_execute_with_cache_hit_skips_execute(cache_setup):
    _, frame, state, cache, executor = cache_setup
    outputs, error, signature = frame.executeWithCache(
        state,
        cache,
        executor,
        consumeCache=True,
        produceCache=True,
    )
    _persist(frame, outputs, signature, cache, executor)

    with patch.object(StepFrame, "execute", side_effect=RuntimeError("should not execute")):
        hit_outputs, hit_error, hit_sig = frame.executeWithCache(
            state,
            cache,
            executor,
            consumeCache=True,
        )

    assert hit_error is None
    assert hit_outputs["external.c"].d == 18
    assert signature == hit_sig
    assert frame.executionMetrics.status == ExecutionStatus.CACHE_HIT


def test_execute_with_produce_only_runs_and_persists(cache_setup):
    _, frame, state, cache, executor = cache_setup
    call_count = 0
    real_execute = StepFrame.execute

    def tracking_execute(self, state):
        nonlocal call_count
        call_count += 1
        return real_execute(self, state)

    with patch.object(StepFrame, "execute", tracking_execute):
        outputs, error, signature = frame.executeWithCache(
            state,
            cache,
            executor,
            produceCache=True,
        )

    assert error is None
    assert signature is not None
    assert call_count == 1
    assert frame.executionMetrics.status == ExecutionStatus.SUCCESS

    _persist(frame, outputs, signature, cache, executor)
    assert signature in cache.backend


def test_both_flags_cache_hit_when_signature_unchanged(cache_setup):
    step, frame, state, cache, executor = cache_setup
    outputs, error, signature = frame.executeWithCache(
        state,
        cache,
        executor,
        consumeCache=True,
        produceCache=True,
    )
    _persist(frame, outputs, signature, cache, executor)

    frame2 = step.createFrame(i="0")
    with patch.object(StepFrame, "execute", side_effect=RuntimeError("should not execute")):
        hit_outputs, hit_error, hit_sig = frame2.executeWithCache(
            state,
            cache,
            executor,
            consumeCache=True,
            produceCache=True,
        )

    assert hit_error is None
    assert hit_outputs["external.c"].d == 18
    assert signature == hit_sig
    assert frame2.executionMetrics.status == ExecutionStatus.CACHE_HIT


def test_both_flags_overwrites_cache_after_execute_on_miss(cache_setup):
    _, frame, state, cache, executor = cache_setup
    call_count = 0
    real_execute = StepFrame.execute

    def tracking_execute(self, state):
        nonlocal call_count
        call_count += 1
        return real_execute(self, state)

    with patch.object(StepFrame, "execute", tracking_execute):
        outputs, error, signature = frame.executeWithCache(
            state,
            cache,
            executor,
            consumeCache=True,
            produceCache=True,
        )

    assert call_count == 1
    _persist(frame, outputs, signature, cache, executor)
    assert signature in cache.backend

    _persist(frame, {"external.c": ModelD(d=99)}, signature, cache, executor)
    assert cache.backend[signature]["external.c"].d == 99


def test_cache_persist_skips_when_error(cache_setup):
    _, frame, state, cache, executor = cache_setup
    _, _, signature = frame.executeWithCache(
        state,
        cache,
        executor,
        consumeCache=True,
        produceCache=True,
    )

    futures = frame.cachePersistFutures(
        None,
        signature,
        cache,
        executor,
        error=ValueError("boom"),
    )

    assert futures == []
    assert len(cache.backend) == 0


def test_cache_persist_produce_purges_existing_entry(cache_setup):
    _, frame, state, cache, executor = cache_setup
    outputs, error, signature = frame.executeWithCache(
        state,
        cache,
        executor,
        consumeCache=True,
        produceCache=True,
    )
    _persist(frame, outputs, signature, cache, executor)
    assert len(cache.backend) == 1

    _persist(frame, {"external.c": ModelD(d=99)}, signature, cache, executor)

    assert cache.backend[signature]["external.c"].d == 99


def test_dict_cache_catalog_purge_for_model(cache_setup):
    _, frame, state, cache, executor = cache_setup
    outputs, error, signature = frame.executeWithCache(
        state,
        cache,
        executor,
        consumeCache=True,
        produceCache=True,
    )
    assert error is None
    _persist(frame, outputs, signature, cache, executor)

    assert cache.purgeForModel(SignatureAddModel) == 1
    assert len(cache.backend) == 0
