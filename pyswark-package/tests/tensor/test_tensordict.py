import numpy as np
import pytest
from pyswark.lib.pydantic import ser_des
from pyswark.tensor.tensordict import MatrixDict, TensorDict, VectorDict


def test_tensordict_item_reports_its_shape():
    model = TensorDict({"a": [[[1, 2, 3], [3, 4, 5]]]})

    assert model["a"].shape == (1, 2, 3)


def test_tensordict_len_counts_keys():
    model = TensorDict({"a": [[[1, 2, 3], [3, 4, 5]]], "b": [[[4, 5, 6], [7, 8, 9]]]})

    assert len(model) == 2
    assert list(model.keys()) == ["a", "b"]


def test_tensordict_accepts_another_tensordict():
    original = TensorDict({"a": [[[1, 2, 3], [3, 4, 5]]]})

    copied = TensorDict(original)

    np.testing.assert_array_equal(copied["a"], original["a"])


def test_tensordict_rejects_a_non_dict():
    with pytest.raises(TypeError, match="must be dict"):
        TensorDict([1, 2, 3])


def test_tensordict_json_round_trip_preserves_string_values():
    model = TensorDict(
        {
            "a": [[[1, 2, 3], [3, 4, 5]]],
            "b": [[["A", "B", "C"], ["X", "Y", "Z"]]],
        }
    )

    restored = ser_des.fromJson(ser_des.toJson(model))

    np.testing.assert_array_equal(model["b"], restored["b"])


def test_vectordict_from_list_uses_int_dtype():
    model = VectorDict({"a": [1, 2, 3]})

    assert isinstance(model["a"], np.ndarray)
    assert model["a"].dtype == np.int64


def test_vectordict_rejects_nested_list():
    with pytest.raises(ValueError, match="1 dimensional"):
        VectorDict({"a": [[1, 2, 3]]})


def test_vectordict_from_list_and_dtype_uses_float():
    model = VectorDict({"a": {"data": [1, 2, 3], "dtype": float}})

    assert isinstance(model["a"], np.ndarray)
    assert model["a"].dtype == np.float64


def test_vectordict_from_ndarray_keeps_int_dtype():
    model = VectorDict({"a": np.array([1, 2, 3])})

    assert isinstance(model["a"], np.ndarray)
    assert model["a"].dtype == np.int64


def test_vectordict_json_round_trip_preserves_values():
    model = VectorDict({"a": np.array([1, 2, 3])})

    restored = ser_des.fromJson(ser_des.toJson(model))

    np.testing.assert_array_equal(model["a"], restored["a"])


def test_vectordict_rejects_two_dimensional_input():
    with pytest.raises(ValueError, match="1 dimensional"):
        VectorDict({"a": [[1, 2], [3, 4]]})


def test_matrixdict_rejects_one_dimensional_input():
    with pytest.raises(ValueError, match="2 dimensional"):
        MatrixDict({"a": [1, 2, 3]})
