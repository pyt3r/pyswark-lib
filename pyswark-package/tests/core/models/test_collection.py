import pytest
from pydantic import ValidationError
from pyswark.core.models import collection, primitive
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
        ([(1, 2, 3), (4, 5)], {1: (2, 3), 4: 5}),
        ([{1: 2}, {3: 4}], {0: {1: 2}, 1: {3: 4}}),
        ([{1: 2}, {2: 3}, (3, 4)], {1: 2, 2: 3, 3: 4}),
        ([{1: 2, 3: 4}, (5, 6)], {1: 2, 3: 4, 5: 6}),
        ([{1: 2}, (3, 4, 5)], {1: 2, 3: (4, 5)}),
        (
            [{"name": "A", "data": 1}, {"name": "B", "data": 2}],
            {0: {"name": "A", "data": 1}, 1: {"name": "B", "data": 2}},
        ),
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


def test_dict_extracts_mixed_pair_forms():
    model = collection.Dict([(1, 2), [3, (4,)], {5, 6}, {7: (8, 9, 10, {11: 12})}])

    assert model.extract() == {1: 2, 3: (4,), 5: 6, 7: (8, 9, 10, {11: 12})}


def test_dict_json_round_trip_keeps_dict_and_set_values():
    model = collection.Dict([(1, 2, 3), (10, {20, 30}), {2, 3, 4}, [7, 8, 9]])

    restored = ser_des.fromJson(model.toJson())

    assert restored.extract() == {1: (2, 3), 10: {20, 30}, 2: {3, 4}, 7: [8, 9]}


def test_dict_accepts_pairs_longer_than_two():
    model = collection.Dict([(1, 2, 3)])

    assert model.extract() == {1: (2, 3)}


@pytest.mark.parametrize(
    ("items", "match"),
    [
        ([(1, 2), (1, 3)], "must be unique"),
        ([{1: 2}, {1: 3}], "must be unique"),
        ([(1,)], "length of 2 or more, got 1"),
    ],
)
def test_dict_rejects_invalid_inputs(items, match):
    with pytest.raises(ValidationError, match=match):
        collection.Dict(items)
