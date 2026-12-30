import pytest
from pyswark.core.extractor import is_extractor
from pyswark.core.models import can_wrap, infer, primitive, unwrap, wrap
from pyswark.core.models.db import Db
from pyswark.lib.pydantic import ser_des


@pytest.mark.parametrize(
    ("model", "expected"),
    [
        (primitive.Int("1.0"), 1),
        (primitive.Float("1.1"), 1.1),
        (primitive.String("1.1"), "1.1"),
        (primitive.Bool(1.0), True),
    ],
)
def test_primitive_extracts_the_coerced_value(model, expected):
    assert model.extract() == expected


def test_string_signature_is_stable():
    model = primitive.String("gdrive2://x")

    assert model.signature() == model.signature()


def test_primitive_as_collection_wraps_the_value():
    wrapped = primitive.String("x").asCollection()

    assert wrapped.extract() == ["x"]


def test_inferred_string_round_trips_through_json():
    model = wrap("1.0")

    restored = ser_des.fromJson(ser_des.toJson(model))

    assert model == restored


def test_wrap_rejects_an_unknown_type():
    with pytest.raises(ValueError, match="cannot wrap"):
        wrap(object())


@pytest.mark.parametrize("value", [None, 1, 1.5, "x", True, [1, None], (1,), {1}, {"a": [None]}])
def test_wrapped_values_round_trip(value):
    assert can_wrap(value)

    restored = ser_des.fromJson(wrap(value).toJson())

    assert restored.value == value
    assert unwrap(restored) == value
    assert type(restored.value) is type(value)


@pytest.mark.parametrize("value", [object(), [object()], {"a": b"x"}])
def test_can_wrap_is_false_for_unsupported_values(value):
    assert not can_wrap(value)


def test_unwrap_rejects_a_plain_value():
    with pytest.raises(TypeError, match="cannot unwrap"):
        unwrap(1)


def test_extractor_protocol_matches_zero_argument_extract():
    class Custom:
        def extract(self):
            return 1

    assert is_extractor(Custom())
    assert is_extractor(wrap(1))
    assert not is_extractor(Db())
    assert not is_extractor(1)


def test_infer_is_a_deprecated_alias():
    with pytest.warns(DeprecationWarning):
        assert infer.Infer(1).value == 1
    with pytest.warns(DeprecationWarning):
        assert primitive.Infer.inScope(1)
