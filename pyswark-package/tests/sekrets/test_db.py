import pytest
from pydantic import ValidationError
from pyswark.sekrets import api
from pyswark.sekrets.models import generic


def test_post_dict_with_name_key_uses_that_name():
    db = api.Db()

    db.post({"name": "rex", "sekret": "rawr", "description": "dinosaur"})

    assert "rex" in db.names()
    assert db.extract("rex")["sekret"] == "rawr"


def test_post_dict_without_name_requires_explicit_name():
    db = api.Db()

    db.post({"sekret": "sssh", "description": "unnamed"}, name="anon")

    assert "anon" in db.names()
    assert db.extract("anon")["sekret"] == "sssh"


@pytest.mark.parametrize(
    "payload, name, sekret",
    [
        ("sekret: y\n", "yamlsek", "y"),
        ('{"sekret": "j"}', "jsonsek", "j"),
        ("- sekret: only\n", "only", "only"),
    ],
    ids=["yaml-mapping", "json-mapping", "single-item-list"],
)
def test_post_string_fallback_stores_generic_sekret(payload, name, sekret):
    db = api.Db()

    db.post(payload, name=name)

    assert db.extract(name)["sekret"] == sekret
    assert isinstance(db.acquire(name), generic.Sekret)


def test_post_multi_item_list_string_is_rejected():
    db = api.Db()

    with pytest.raises(TypeError, match="cannot store"):
        db.post("- a\n- b\n", name="listy")

    assert db.names() == []


def test_post_unparseable_string_is_rejected():
    db = api.Db()

    with pytest.raises(TypeError, match="cannot store"):
        db.post("{{{", name="bad")

    assert db.names() == []


def test_post_dict_missing_sekret_field_is_rejected():
    db = api.Db()

    with pytest.raises(ValidationError, match="sekret"):
        db.post({"nope": 1}, name="nope")

    assert db.names() == []


def test_yaml_mapping_name_overrides_explicit_name():
    db = api.Db()

    db.post("name: yamlsek\nsekret: y\n", name="ignored")

    assert db.names() == ["yamlsek"]
    assert db.extract("yamlsek")["sekret"] == "y"
