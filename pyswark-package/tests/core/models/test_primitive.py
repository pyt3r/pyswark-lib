import pytest
from pyswark.core.models import primitive
from pyswark.core.models.infer import Infer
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
    model = primitive.Infer("1.0")

    restored = ser_des.fromJson(ser_des.toJson(model))

    assert model == restored


def test_infer_rejects_an_unknown_type():
    with pytest.raises(ValueError, match="could not infer"):
        Infer(object())
