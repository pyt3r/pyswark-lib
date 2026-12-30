from pyswark.core.models import body
from pyswark.lib.pydantic import base


class SampleModel(base.BaseModel):
    a: int
    b: str


class VersionedSample(base.BaseModel):
    a: int
    b: str
    version: int | None = None


def test_body_stores_the_class_path_and_json_contents():
    wrapped = body.Body(model=SampleModel(a=1, b="hello"))

    assert "SampleModel" in wrapped.model
    assert isinstance(wrapped.contents, str)


def test_extract_restores_the_original_model():
    wrapped = body.Body(model=SampleModel(a=42, b="world"))

    extracted = wrapped.extract()

    assert isinstance(extracted, SampleModel)
    assert extracted.a == 42
    assert extracted.b == "world"


def test_body_json_round_trip_restores_the_inner_model():
    wrapped = body.Body(model=SampleModel(a=100, b="test"))

    restored = body.Body.fromJson(wrapped.toJson())
    extracted = restored.extract()

    assert extracted.a == 100
    assert extracted.b == "test"


def test_unversioned_body_version_is_none():
    wrapped = body.Body(model=SampleModel(a=1, b="hello"))

    assert wrapped.version is None
    assert '"version"' not in wrapped.contents


def test_extract_injects_a_stored_version_missing_from_contents():
    wrapped = body.Body(model=VersionedSample.getUri(), contents='{"a": 1, "b": "x"}', version=2)

    extracted = wrapped.extract()

    assert extracted.a == 1
    assert extracted.version == 2


def test_body_from_explicit_model_path_and_contents():
    wrapped = body.Body(model=SampleModel.getUri(), contents={"a": 5, "b": "explicit"})

    extracted = wrapped.extract()

    assert extracted.a == 5
    assert extracted.b == "explicit"


def test_body_sqlmodel_round_trip_preserves_the_inner_model():
    original = body.Body(model=SampleModel(a=99, b="database"))

    sql_model = original.asSQLModel()
    restored = sql_model.asModel()
    extracted = restored.extract()

    assert isinstance(sql_model, body.BodySQLModel)
    assert sql_model.model == original.model
    assert sql_model.contents == original.contents
    assert isinstance(extracted, SampleModel)
    assert extracted.a == 99
    assert extracted.b == "database"


def test_body_base_is_the_model_class():
    assert body.Body.Base is base.BaseModel
