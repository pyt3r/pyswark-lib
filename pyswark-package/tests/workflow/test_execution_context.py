import pytest
from pydantic import ValidationError
from pyswark.core.models import primitive
from pyswark.lib.pydantic import base
from pyswark.workflow.execution_context import (
    ExecutionContext,
    NullExecutionContext,
    PeerRef,
)
from pyswark.workflow.state import State
from pyswark.workflow.step import Step
from pyswark.workflow.step import step as step_module

from workflow.step.helpers import AddModel


@pytest.fixture
def peer_frame(monkeypatch):
    # pyswark ships no model with peers, so supply one through the lookup hook.
    peers = [PeerRef(group="peer-group", stateSlot="peer_out")]
    monkeypatch.setattr(step_module, "_peerDependenciesForModel", lambda _model: peers)
    step = Step(model=AddModel, inputs={"a": "a", "b": "b"}, outputs={"c": "c"})
    return step.createFrame(i="0")


class PeerValue(base.BaseModel):
    v: int


class StubExecutionContext(ExecutionContext):
    def __init__(self, peer_values):
        self.arenaRoot = None
        self.executableId = "self"
        self._peer_values = peer_values

    def resolvePeer(self, *, group=None, executableId=None):
        raise AssertionError("resolvePeer is not used by these tests")

    def readPeerState(self, peer: PeerRef):
        key = peer.executableId or peer.group
        return self._peer_values[f"{key}:{peer.stateSlot}"]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"stateSlot": "clean"},
        {"group": "g", "executableId": "id", "stateSlot": "clean"},
    ],
    ids=["neither", "both"],
)
def test_peer_ref_requires_exactly_one_target(kwargs):
    with pytest.raises(ValidationError, match="exactly one of group or executableId"):
        PeerRef(**kwargs)


def test_peer_ref_accepts_group_or_executable_id():
    by_group = PeerRef(group="g", stateSlot="clean")
    by_id = PeerRef(executableId="run-1", stateSlot="clean")

    assert by_group.group == "g"
    assert by_id.executableId == "run-1"


def test_null_context_raises_when_resolving_or_reading_peers():
    ctx = NullExecutionContext()
    peer = PeerRef(group="g", stateSlot="clean")

    with pytest.raises(RuntimeError, match="not running with an execution context"):
        ctx.resolvePeer(group="g")
    with pytest.raises(RuntimeError, match="not running with an execution context"):
        ctx.readPeerState(peer)


@pytest.mark.parametrize(
    "value",
    [PeerValue(v=3), primitive.Int(3), 3],
    ids=["model", "primitive", "inferred-int"],
)
def test_peer_state_signature_hashes_supported_values(value):
    ctx = StubExecutionContext({"g:clean": value})
    peer = PeerRef(group="g", stateSlot="clean")

    assert ctx.peerStateSignature(peer)


def test_peer_state_signature_rejects_unsupported_values():
    ctx = StubExecutionContext({"g:clean": {"not": "inferrable"}})
    peer = PeerRef(group="g", stateSlot="clean")

    with pytest.raises(TypeError, match="BaseModel or primitive"):
        ctx.peerStateSignature(peer)


def test_peer_state_change_changes_step_signature(peer_frame):
    state = State(backend={"a": 1, "b": 2})
    ctx_a = StubExecutionContext({"peer-group:peer_out": PeerValue(v=1)})
    ctx_b = StubExecutionContext({"peer-group:peer_out": PeerValue(v=2)})

    sig_a = peer_frame.signature(state, executionContext=ctx_a)
    sig_b = peer_frame.signature(state, executionContext=ctx_b)

    assert len(sig_a) == 4
    assert sig_a != sig_b


def test_peer_model_is_not_cache_eligible_without_context(peer_frame):

    assert not peer_frame._cacheEligible(None)
    assert peer_frame._cacheEligible(StubExecutionContext({}))
