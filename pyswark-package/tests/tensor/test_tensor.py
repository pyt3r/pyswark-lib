import numpy as np
import pytest
from pyswark.lib.pydantic import ser_des
from pyswark.tensor.tensor import Matrix, Tensor, Vector


def test_tensor_reports_its_shape():
    model = Tensor([[[1, 2, 3], [3, 4, 5]]])

    assert model.shape == (1, 2, 3)


def test_vector_from_list_is_an_ndarray():
    model = Vector([1, 2, 3])

    assert isinstance(model.vector, np.ndarray)
    np.testing.assert_array_equal(model.vector, [1, 2, 3])


def test_vector_from_tuple_is_an_ndarray():
    model = Vector((1, 2, 3))

    np.testing.assert_array_equal(model.vector, [1, 2, 3])


def test_vector_rejects_nested_list():
    with pytest.raises(ValueError, match="1 dimensional"):
        Vector([[1, 2, 3]])


def test_vector_from_list_and_dtype_uses_that_dtype():
    model = Vector({"data": [1, 2, 3], "dtype": float})

    assert isinstance(model.vector, np.ndarray)
    assert model.vector.dtype == np.float64


def test_vector_from_ndarray_keeps_values():
    model = Vector(np.array([1, 2, 3]))

    np.testing.assert_array_equal(model.vector, [1, 2, 3])


def test_vector_json_round_trip_preserves_numeric_values():
    model = Vector(np.array([1, 2, 3]))

    restored = ser_des.fromJson(ser_des.toJson(model))

    np.testing.assert_array_equal(model.vector, restored.vector)


def test_vector_json_round_trip_preserves_string_values():
    model = Vector(["a", "b", "c"])

    restored = ser_des.fromJson(ser_des.toJson(model))

    np.testing.assert_array_equal(model.vector, restored.vector)


def test_vector_rejects_two_dimensional_input():
    with pytest.raises(ValueError, match="1 dimensional"):
        Vector([[1, 2], [3, 4]])


def test_vector_rejects_a_scalar():
    with pytest.raises(TypeError, match="not array-like"):
        Vector(1)


def test_matrix_exposes_the_underlying_array():
    model = Matrix([[1, 2, 3], [4, 5, 6]])

    np.testing.assert_array_equal(model.matrix, [[1, 2, 3], [4, 5, 6]])


def test_matrix_rejects_one_dimensional_input():
    with pytest.raises(ValueError, match="2 dimensional"):
        Matrix([1, 2, 3])
