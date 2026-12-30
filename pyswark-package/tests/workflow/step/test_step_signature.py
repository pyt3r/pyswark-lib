import pytest
from pyswark.core.models import primitive
from pyswark.workflow.executable.cache_catalog import (
    INPUT_SIGNATURE_PREFIX_LEN,
    cache_entry_name,
    model_class_label,
)
from pyswark.workflow.state import State
from pyswark.workflow.step import Step
from pyswark.workflow.step.model import IODef
from pyswark.workflow.step.rename import buildStateRenameStep

from workflow.step.helpers import (
    AddModel,
    CacheDisabledModel,
    HtmlOutModel,
    ModelInput,
    SignatureAddModel,
    VersionedAnchor,
    _VersionedPayload,
)

ANCHOR_PATH = f"{VersionedAnchor.__module__}.{VersionedAnchor.__qualname__}"


def _frame(*, model=AddModel, modelVersion=None):
    step = Step(
        model=model,
        modelVersion=modelVersion,
        inputs={"external.a": "a", "external.b": "b"},
        outputs={"c": "external.c"},
    )
    return step.createFrame(i="0")


def _payload_state(a=1, b=2):
    return State(
        backend={
            "external.a": _VersionedPayload(a=a, b=b),
            "external.b": _VersionedPayload(a=3, b=4),
        }
    )


def test_signature_is_stable_for_same_inputs():
    frame = _frame()
    state = _payload_state()

    assert frame.signature(state) == frame.signature(state)


def test_signature_uses_model_class_and_input_prefix():
    frame = _frame()
    state = _payload_state()

    sig = frame.signature(state)

    assert sig[0] == model_class_label(AddModel.getUri())
    assert sig[1] is None
    assert len(sig[2]) == INPUT_SIGNATURE_PREFIX_LEN
    assert cache_entry_name(sig) == f"{sig[0]}-0-{sig[2]}"


def test_signature_changes_when_model_version_changes():
    step_v_none = Step(
        model=ANCHOR_PATH,
        modelVersion=None,
        inputs={"external.a": "a", "external.b": "b"},
        outputs={"c": "external.c", "tag": "external.tag"},
    )
    step_v_one = Step(
        model=ANCHOR_PATH,
        modelVersion=1,
        inputs={"external.a": "a", "external.b": "b"},
        outputs={"c": "external.c", "tag": "external.tag"},
    )
    state = _payload_state()

    no_version = step_v_none.createFrame(i="0").signature(state)
    with_version = step_v_one.createFrame(i="0").signature(state)

    assert no_version != with_version


def test_signature_changes_when_inputs_change():
    frame = _frame()

    assert frame.signature(_payload_state(a=1)) != frame.signature(_payload_state(a=99))


def test_signature_requires_signature_capable_inputs():
    frame = _frame()
    state = State(
        backend={
            "external.a": {"not": "inferrable"},
            "external.b": _VersionedPayload(a=3, b=4),
        }
    )

    with pytest.raises(TypeError, match="primitive"):
        frame.signature(state)


def test_signature_accepts_primitive_and_inferred_inputs():
    frame = _frame()
    primitive_state = State(
        backend={
            "external.a": primitive.Int(1),
            "external.b": primitive.Int(2),
        }
    )
    inferred_state = State(backend={"external.a": 1, "external.b": 2})

    assert frame.signature(primitive_state)
    assert frame.signature(inferred_state)


def test_cache_output_slot_uris_from_rename_io_defs():
    step = buildStateRenameStep({"src": "dst"}, io_by_target={"dst": IODef(extension="txt")})
    frame = step.createFrame(i="0")

    assert frame.cacheOutputSlotUris() == {"dst": "dst.txt"}


def test_cache_output_slot_uris_from_io_defs():
    step = Step(
        model=HtmlOutModel,
        inputs={"uri": "uri"},
        outputs={"html": "html"},
    )
    frame = step.createFrame(i="0")

    assert frame.cacheOutputSlotUris() == {"html": "html.html"}


def test_cache_disabled_model_is_not_cache_eligible():
    step = Step(
        model=CacheDisabledModel,
        inputs={"a": "a"},
        outputs={"c": "c"},
    )
    frame = step.createFrame(i="0")

    assert not frame._cacheEligible(None)


def test_signature_add_model_uses_typed_inputs():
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

    assert frame.signature(state)[0] == "SignatureAddModel"
