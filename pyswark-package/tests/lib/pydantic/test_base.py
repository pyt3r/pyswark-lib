from datetime import datetime

import pydantic
import pytest
from pydantic import PrivateAttr, ValidationError
from pyswark.lib.pydantic import BaseModel, fromDict, fromJson, toDict, toJson


class Child(BaseModel):
    n: int


class Parent(BaseModel):
    child: Child
    label: str


class WithDefault(BaseModel):
    y: int | None = 5


class WithDatetime(BaseModel):
    createdAt: datetime


class RootModel(pydantic.RootModel):
    root: Parent


class WithPrivate(BaseModel):
    x: int
    _auto: int = 2
    _declared: int = PrivateAttr(default=1)


def test_nested_round_trip_through_json_and_methods():
    obj = Parent(child=Child(n=1), label="2")

    restored_from_helper = fromJson(toJson(obj))
    restored_from_method = fromJson(obj.toJson())

    assert restored_from_helper == obj
    assert restored_from_method == obj


def test_root_model_round_trip():
    obj = RootModel(child=Child(n=1), label="2")

    assert fromJson(toJson(obj)) == obj


def test_datetime_round_trip_uses_json_mode():
    obj = WithDatetime(createdAt=datetime(2026, 5, 11, 7, 0, 0))

    serialized = toDict(obj)

    assert serialized["contents"]["createdAt"] == "2026-05-11T07:00:00"
    assert "version" not in serialized["contents"]
    assert fromDict(serialized) == obj


def test_none_field_round_trips_instead_of_applying_the_default():
    obj = WithDefault(y=None)

    contents = obj.toDict()["contents"]

    assert contents["y"] is None
    assert "version" not in contents
    assert WithDefault.fromDict(obj.toDict()).y is None


def test_unknown_field_is_rejected():
    with pytest.raises(ValidationError):
        Child(n=1, extra=2)


def test_private_attribute_cannot_be_passed_at_construction():
    with pytest.raises(ValidationError):
        WithPrivate(x=1, _auto=9)


def test_private_attributes_are_kept_compared_and_not_serialized():
    obj = WithPrivate(x=1)
    assert obj._auto == 2
    assert obj._declared == 1
    obj._runtime = 3
    assert obj._runtime == 3

    other = WithPrivate(x=1)
    assert obj == other
    other._auto = 9
    assert obj != other
    other._auto = 2
    other._declared = 5
    assert obj != other

    contents = obj.toDict()["contents"]
    assert contents == {"x": 1}
    restored = fromDict(obj.toDict())
    assert restored.x == 1
    assert restored._auto == 2
    assert restored._declared == 1
    assert not hasattr(restored, "_runtime")


def test_signature_tracks_the_envelope():
    first = Child(n=1)
    second = Child(n=1)
    changed = Child(n=2)

    assert first.signature() == second.signature()
    assert first.signature() != changed.signature()
    assert len(first.signature()) == 64
