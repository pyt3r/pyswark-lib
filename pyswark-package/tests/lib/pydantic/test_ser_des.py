import pytest
from pyswark.lib.pydantic import BaseModel, fromDict, fromJson, isSerializedDict, toDict, toJson


class Outer(BaseModel):
    class Inner(BaseModel):
        n: int


class Row(BaseModel):
    n: int


class Other(BaseModel):
    n: int


def test_is_serialized_dict_accepts_the_envelope_and_a_top_level_version():
    assert isSerializedDict({"model": "a.B", "contents": {}})
    assert isSerializedDict({"model": "a.B", "contents": {}, "version": 1})
    assert not isSerializedDict({"model": "a.B"})
    assert not isSerializedDict({"model": "a.B", "contents": {}, "extra": 1})
    assert not isSerializedDict(["model"])  # type: ignore[arg-type]


def test_top_level_version_is_ignored_when_reading():
    obj = Row(n=4)
    envelope = toDict(obj)
    envelope["version"] = 99
    assert fromDict(envelope) == obj


def test_nested_class_qualname_round_trips():
    obj = Outer.Inner(n=3)
    restored = fromJson(toJson(obj))
    assert type(restored) is Outer.Inner
    assert restored == obj


def test_malformed_envelope_names_the_keys():
    with pytest.raises(ValueError, match="contents"):
        fromDict({"model": "a.B"})


def test_contents_must_be_an_object():
    with pytest.raises(ValueError, match="contents"):
        fromDict({"model": "a.B", "contents": [1]})


def test_unknown_class_path_raises():
    with pytest.raises(TypeError, match="could not import"):
        fromDict({"model": "no.such.Class", "contents": {}})


def test_path_that_resolves_to_a_non_model_raises():
    with pytest.raises(TypeError, match="not a pydantic.BaseModel"):
        fromDict({"model": "pyswark.lib.pydantic.registry.registry", "contents": {}})


def test_subclass_from_json_rejects_a_different_type():
    with pytest.raises(TypeError, match="Other"):
        Other.fromJson(Row(n=1).toJson())


def test_json_must_be_an_object():
    with pytest.raises(ValueError, match="JSON object"):
        fromJson("[1, 2]")
