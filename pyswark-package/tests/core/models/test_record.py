import pytest
from pyswark.core.models import body, info, record
from pyswark.lib.pydantic import base


class DataModel(base.BaseModel):
    x: int
    y: str


def test_record_keeps_info_and_body_objects():
    rec = record.Record(
        info=info.Info(name="sensor_data"),
        body=body.Body(model=DataModel(x=100, y="reading")),
    )

    assert rec.info.name == "sensor_data"
    assert isinstance(rec.body, body.Body)


def test_record_coerces_an_info_dict():
    rec = record.Record(
        info={"name": "from_dict"},
        body=body.Body(model=DataModel(x=50, y="config")),
    )

    assert rec.info.name == "from_dict"
    assert isinstance(rec.info, info.Info)


def test_record_json_round_trip_restores_the_inner_model():
    original = record.Record(
        info=info.Info(name="the_answer"),
        body=body.Body(model=DataModel(x=42, y="answer")),
    )

    restored = record.Record.fromJson(original.toJson())
    extracted = restored.body.extract()

    assert restored.info.name == "the_answer"
    assert isinstance(restored, record.Record)
    assert isinstance(restored.info, info.Info)
    assert isinstance(restored.body, body.Body)
    assert isinstance(extracted, DataModel)
    assert extracted.x == 42
    assert extracted.y == "answer"


def test_record_acquire_returns_the_inner_model():
    rec = record.Record(
        info=info.Info(name="typed_record"),
        body=body.Body(model=DataModel(x=1, y="typed")),
    )

    extracted = rec.to_model()

    assert isinstance(extracted, DataModel)
    assert extracted.x == 1


def test_record_sqlmodel_round_trip_preserves_the_inner_model():
    original = record.Record(
        info=info.Info(name="sql_test"),
        body=body.Body(model=DataModel(x=777, y="persist_me")),
    )

    sql_record = original.asSQLModel()
    restored = sql_record.asModel()
    extracted = restored.body.extract()

    assert isinstance(sql_record, record.RecordSQLModel)
    assert isinstance(sql_record.info, info.InfoSQLModel)
    assert isinstance(sql_record.body, body.BodySQLModel)
    assert restored.info.name == "sql_test"
    assert isinstance(extracted, DataModel)
    assert extracted.x == 777
    assert extracted.y == "persist_me"


def test_record_sqlmodel_as_model_requires_info_then_body():
    sql_record = record.RecordSQLModel(id=7, info_id=1, body_id=2)

    with pytest.raises(ValueError, match="missing info"):
        sql_record.asModel()

    sql_record.info = info.InfoSQLModel(id=1, name="x", date_created=None, date_modified=None)
    with pytest.raises(ValueError, match="missing body"):
        sql_record.asModel()


def test_body_sqlmodel_as_model_requires_a_model_uri():
    sql_body = body.BodySQLModel(id=3, model=None, contents="{}")

    with pytest.raises(ValueError, match="no model URI"):
        sql_body.asModel()
