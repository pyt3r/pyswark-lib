from pydantic import Field, field_validator
from pyswark.core.models import xputs
from pyswark.core.models.function import FunctionModel
from pyswark.lib.pydantic import ser_des


class Inputs(xputs.BaseInputs):
    data: int

    @field_validator("data", mode="before")
    def _data(cls, data):
        assert float(data) > 0
        return data


class Outputs(xputs.BaseOutputs):
    data: float


class MultiplyBy10(FunctionModel):
    inputs: Inputs
    outputs: Outputs = Field(default=None, description="")

    @staticmethod
    def function(inputs: Inputs):
        return inputs.data * 10


def test_function_model_multiplies_the_input_by_10():
    model = MultiplyBy10(inputs=Inputs(5))

    assert model.outputs.data == 50


def test_function_model_coerces_a_bare_input():
    model = MultiplyBy10(inputs=5)

    assert model.outputs.data == 50


def test_function_model_round_trips_through_json():
    model = MultiplyBy10(inputs=5)

    restored = ser_des.fromJson(ser_des.toJson(model))

    assert model == restored
