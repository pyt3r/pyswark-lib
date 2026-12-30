import pytest
from pydantic import ValidationError
from pyswark.core.models import collection, primitive
from pyswark.core.models.info import Info
from pyswark.lib.pydantic import ser_des

MIXED = [False, 1, primitive.Bool(1), 1.0, primitive.Float("1.0"), "1.0"]
EXTRACTED = (False, 1, True, 1.0, 1.0, "1.0")


def test_tuple_extracts_nested_primitives():
    model = collection.Tuple(MIXED)

    assert model.extract() == EXTRACTED


def test_tuple_json_round_trip_keeps_extracted_values():
    model = collection.Tuple(MIXED)

    restored = ser_des.fromJson(model.toJson())

    assert restored.extract() == EXTRACTED


def test_nested_tuple_json_round_trip_keeps_extracted_values():
    inner = collection.Tuple((False,))
    model = collection.Tuple((((inner,), inner), inner))

    restored = ser_des.fromJson(model.toJson())

    assert restored.extract() == model.extract()


def test_set_json_round_trip_keeps_extracted_values():
    model = collection.Set(MIXED)

    restored = ser_des.fromJson(model.toJson())

    assert restored.extract() == set(EXTRACTED)


def test_nested_list_json_round_trip_keeps_extracted_values():
    inner = collection.List([False])
    model = collection.List([[[inner], inner], inner])

    restored = ser_des.fromJson(model.toJson())

    assert restored.extract() == model.extract()


@pytest.mark.parametrize(
    ("items", "expected"),
    [
        ([1, 2, 3], {0: 1, 1: 2, 2: 3}),
        ([(1, 2), [4, 5]], {1: 2, 4: 5}),
        ([(1, 2, 3)], {0: (1, 2, 3)}),
        ([{1: 2}, {3: 4}], {0: {1: 2}, 1: {3: 4}}),
    ],
)
def test_list_as_dict_uses_keys_or_enumeration(items, expected):
    result = collection.List(items).asDict()

    assert isinstance(result, collection.Dict)
    assert result.extract() == expected


def test_list_as_dict_rejects_duplicate_keys():
    model = collection.List([(1, 2), (1, 4)])

    with pytest.raises(ValueError, match="must be unique"):
        model.asDict()


def test_dict_extracts_nested_primitives():
    model = collection.Dict({1: 2, "3": (primitive.Bool(0),)})

    assert model.extract() == {1: 2, "3": (False,)}


def test_dict_json_round_trip_keeps_extracted_values():
    model = collection.Dict({1: 2, "3": (primitive.Bool(0),)})

    restored = ser_des.fromJson(model.toJson())

    assert restored.extract() == {1: 2, "3": (False,)}


def test_dict_accepts_key_value_pairs():
    model = collection.Dict([(1, 2), [3, (4,)], (5, {6})])

    assert model.value == {1: 2, 3: (4,), 5: {6}}


def _legacy(entries):
    encoded = collection.List(entries).inputs
    return {"model": collection.Dict.getUri(), "contents": {"inputs": encoded}}


def test_dict_reads_legacy_encodings():
    legacy = _legacy([(1, 2, 3), {4, 5, 6}, [7, 8, 9], {10: 11, 12: 13}])

    model = ser_des.fromDict(legacy)

    assert model.value == {1: (2, 3), 4: (5, 6), 7: [8, 9], 10: 11, 12: 13}
    assert ser_des.fromJson(model.toJson()).value == model.value


def test_dict_reads_nested_legacy_encodings():
    model = ser_des.fromDict(_legacy([("a", _legacy([(1, 2, 3)]))]))

    assert model.value == {"a": {1: (2, 3)}}


@pytest.mark.parametrize(
    ("items", "match"),
    [
        ([(1, 2), (1, 3)], "must be unique"),
        ([(1,)], "must be a .key, value. pair"),
        ([(1, 2, 3)], "must be a .key, value. pair"),
        ([{1: 2}], "must be a .key, value. pair"),
        ([{1, 2}], "must be a .key, value. pair"),
        ([([1], 2)], "unhashable key"),
    ],
)
def test_dict_rejects_invalid_inputs(items, match):
    with pytest.raises(ValidationError, match=match):
        collection.Dict(items)


def test_dict_stores_each_entry_as_a_tuple_envelope():
    model = collection.Dict({"a": 1})

    assert model.inputs == [collection.Tuple(("a", 1)).toDict()]


def test_dict_keeps_its_established_signature():
    model = collection.Dict({"a": {"b": {"c": [1, (2, 3), {"d": 4}]}}})

    assert model.signature() == "f6705ca74aad21f4898cd340005e12e44c17c6de7e6396491cd0d0603c609c79"


def test_dict_normalizes_a_coerced_envelope():
    envelope = {"model": primitive.Int.getUri(), "contents": {"inputs": "7"}}

    assert collection.Dict({"a": envelope}).inputs == collection.Dict({"a": 7}).inputs


def test_dict_rejects_an_unsupported_nested_value():
    with pytest.raises(ValidationError, match="Cannot handle"):
        collection.Dict({"a": {"b": object()}})


def _info(name):
    return Info(name=name, date_created="2024-01-01", date_modified="2024-01-01")


@pytest.mark.parametrize(
    "build",
    [
        lambda: collection.Dict({"a": _info("x")}),
        lambda: collection.Dict({"a": {1, 2}}),
        lambda: collection.Dict({(1, 2): "x"}),
        lambda: collection.Dict({1: "x", "a": "y"}),
        lambda: collection.List([{1, 2}, _info("x")]),
    ],
    ids=["model", "set", "tuple-key", "mixed-keys", "list"],
)
def test_signature_supports_every_value_kind(build):
    model = build()

    assert ser_des.fromJson(model.toJson()).signature() == model.signature()


def test_signature_ignores_set_order():
    assert collection.Set([1, 2, 3]).signature() == collection.Set([3, 2, 1]).signature()


def test_signature_tells_models_apart():
    one = collection.Dict({"a": _info("x")}).signature()

    assert one != collection.Dict({"a": _info("y")}).signature()
