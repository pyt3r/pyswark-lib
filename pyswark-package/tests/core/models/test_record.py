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
