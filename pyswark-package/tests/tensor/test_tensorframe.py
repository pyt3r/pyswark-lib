import numpy as np
import pytest
from pyswark.lib.pydantic import ser_des
from pyswark.tensor.tensorframe import TensorFrame, VectorFrame

FRAME = {
    "a": [1, 2, 3],
    "b": [["a", "A"], ["b", "B"], ["c", "C"]],
}


def test_tensorframe_from_dict_exposes_columns_and_records():
    frame = TensorFrame(FRAME)

    assert len(frame) == 3
    np.testing.assert_array_equal(frame["a"], np.array([1, 2, 3]))
    np.testing.assert_array_equal(frame["b"][0], np.array(["a", "A"]))

    record = frame.getRecord(0)
    assert record["a"] == 1
    np.testing.assert_array_equal(record["b"], np.array(["a", "A"]))


def test_tensorframe_rejects_mismatching_lengths():
    with pytest.raises(ValueError, match="All array lengths must match"):
        TensorFrame({"a": [1, 2, 3], "b": ["a", "b"]})


def test_tensorframe_rejects_overwriting_an_existing_column():
    frame = TensorFrame({"a": [1, 2, 3]})

    with pytest.raises(ValueError, match="cannot overwrite"):
        frame["a"] = [4, 5, 6]


def test_empty_tensorframe_has_no_length():
    frame = TensorFrame({})

    with pytest.raises(ValueError, match="length not yet set"):
        len(frame)


def test_tensorframe_merge_keeps_both_column_sets():
    frame = TensorFrame(FRAME)
    other = TensorFrame({"c": [4, 5, 6], "d": "x y z".split()})

    merged = frame.merge(other)

    assert list(merged.keys()) == ["a", "b", "c", "d"]


def test_tensorframe_json_round_trip_preserves_values():
    frame = TensorFrame(FRAME)

    restored = ser_des.fromJson(ser_des.toJson(frame))

    np.testing.assert_array_equal(frame["a"], restored["a"])


def test_vectorframe_json_round_trip_preserves_values():
    frame = VectorFrame({"a": [1, 2, 3], "b": ["X", "Y", "Z"]})

    restored = ser_des.fromJson(ser_des.toJson(frame))

    np.testing.assert_array_equal(frame["a"], restored["a"])


def test_vectorframe_rejects_matrix_columns():
    with pytest.raises(ValueError, match="1 dimensional"):
        VectorFrame({"a": [1, 2, 3], "b": [["a", "A"], ["b", "B"], ["c", "C"]]})


def test_vectorframe_rejects_mismatching_lengths():
    with pytest.raises(ValueError, match="All array lengths must match"):
        VectorFrame({"a": [1, 2, 3], "b": [1, 2]})
