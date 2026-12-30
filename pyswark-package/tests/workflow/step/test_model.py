import pytest
from pyswark.workflow.step.model import ParseExecuteMethod, StepModel


class ExampleModel(StepModel):
    x: int

    def execute(self):
        return self.Return({"a": self.x, "b": self.x + 1})


class MultipleReturnModel(StepModel):
    x: int

    def execute(self):
        if self.x > 0:
            return self.Return({"a": self.x})
        return self.Return({"b": self.x})


class InvalidReturnModel(StepModel):
    x: int

    def execute(self):
        return {"a": self.x}


class BareReturnModel(StepModel):
    x: int

    def execute(self):
        return self.x


class ExtraArgReturnModel(StepModel):
    x: int

    def execute(self):
        return self.Return({"a": self.x}, "extra")


class NonDictReturnModel(StepModel):
    x: int

    def execute(self):
        return self.Return(["a"])


class NonStringKeyModel(StepModel):
    x: int

    def execute(self):
        return self.Return({1: self.x})


def test_get_model_outputs_extracts_literal_keys():
    assert ExampleModel.getModelOutputs() == ["a", "b"]


def test_get_model_outputs_parses_subclass_execute_directly():
    class ExampleModelExtended(ExampleModel):
        def execute(self):
            return self.Return({"a": self.x, "b": self.x + 1, "c": self.x + 2})

    assert ExampleModelExtended.getModelOutputs() == ["a", "b", "c"]


def test_run_unpacks_return():
    model = ExampleModel(x=2)

    assert model.run() == {"a": 2, "b": 3}


def test_get_model_outputs_raises_on_multiple_returns():
    with pytest.raises(ValueError, match="exactly one return"):
        MultipleReturnModel.getModelOutputs()


def test_get_model_outputs_raises_on_invalid_return_shape():
    with pytest.raises(ValueError, match="self.Return"):
        InvalidReturnModel.getModelOutputs()


@pytest.mark.parametrize(
    ("model", "match"),
    [
        (BareReturnModel, "self.Return"),
        (ExtraArgReturnModel, "exactly one positional arg"),
        (NonDictReturnModel, "dict literal"),
        (NonStringKeyModel, "string literals"),
    ],
    ids=["bare-return", "extra-arg", "non-dict", "non-string-key"],
)
def test_get_model_outputs_rejects_unsupported_return_shapes(model, match):
    with pytest.raises(ValueError, match=match):
        model.getModelOutputs()


def test_parse_execute_method_loads_model_from_dotted_path():
    parser = ParseExecuteMethod(model="workflow.step.test_model.ExampleModel")

    assert parser.getKeys() == ["a", "b"]
    assert parser._resolveModelClass() is ExampleModel


def test_parse_execute_method_accepts_python_uri_prefix():
    parser = ParseExecuteMethod(model="python://workflow.step.test_model.ExampleModel")

    assert parser.getKeys() == ["a", "b"]


def test_step_model_execute_is_abstract():
    with pytest.raises(NotImplementedError):
        StepModel().execute()
