import numpy as np
from pyswark.core.models import converter, xputs
from pyswark.lib.pydantic import ser_des


class Inputs(xputs.BaseInputs):
    data: list


class ToArray(converter.ConverterModel):
    inputs: Inputs

    @staticmethod
    def convert(inputs: Inputs):
        return np.array(inputs.data)


def test_converter_outputs_a_numpy_array():
    model = ToArray([1, 2, 3])

    assert isinstance(model.outputs, np.ndarray)
    np.testing.assert_array_equal(model.outputs, np.array([1, 2, 3]))


def test_converter_round_trips_through_json():
    model = ToArray([1, 2, 3])

    restored = ser_des.fromJson(ser_des.toJson(model))

    np.testing.assert_array_equal(model.outputs, restored.outputs)
