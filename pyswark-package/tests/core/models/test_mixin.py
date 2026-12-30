import importlib
import sys

import pytest
from pyswark.core.models.mixin import TypeCheck
from pyswark.lib.pydantic import base


class ParentModel(base.BaseModel):
    name: str


class ChildModel(ParentModel):
    age: int


class UnrelatedModel(base.BaseModel):
    value: float


def test_import_type_resolves_a_class_path():
    imported = TypeCheck.importType("pyswark.lib.pydantic.base.BaseModel")

    assert imported is base.BaseModel


def test_import_type_returns_a_class_unchanged():
    assert TypeCheck.importType(ParentModel) is ParentModel


def test_import_type_returns_the_class_of_an_instance():
    assert TypeCheck.importType(ParentModel(name="Alice")) is ParentModel


def test_is_same_type_accepts_a_class_or_its_uri():
    assert TypeCheck.isSameType(ParentModel, ParentModel)
    assert TypeCheck.isSameType(ParentModel, ParentModel.getUri())
    assert not TypeCheck.isSameType(ParentModel, ChildModel)


def test_is_subclass_follows_inheritance():
    base_uri = base.BaseModel.getUri()

    assert TypeCheck.isSubclass(ChildModel, ParentModel)
    assert TypeCheck.isSubclass(ParentModel, base_uri)
    assert TypeCheck.isSubclass(ChildModel, base_uri)
    assert not TypeCheck.isSubclass(ParentModel, ChildModel)
    assert not TypeCheck.isSubclass(UnrelatedModel, ParentModel)


def test_is_instance_accepts_a_parent_or_its_uri():
    parent = ParentModel(name="Alice")
    child = ChildModel(name="Bob", age=25)

    assert TypeCheck.isInstance(parent, ParentModel)
    assert TypeCheck.isInstance(child, ChildModel)
    assert TypeCheck.isInstance(child, ParentModel)
    assert TypeCheck.isInstance(parent, ParentModel.getUri())
    assert not TypeCheck.isInstance(parent, ChildModel)


def test_check_if_allowed_type_accepts_listed_types():
    allowed = [ParentModel.getUri(), ChildModel.getUri()]

    TypeCheck.checkIfAllowedType(ParentModel, allowed)
    TypeCheck.checkIfAllowedType(ChildModel.getUri(), allowed)


def test_check_if_allowed_type_rejects_an_unlisted_type():
    allowed = [ParentModel.getUri(), ChildModel.getUri()]

    with pytest.raises(ValueError, match="is not an allowed type"):
        TypeCheck.checkIfAllowedType(UnrelatedModel, allowed)


def test_check_if_allowed_subtype_accepts_a_child():
    TypeCheck.checkIfAllowedSubType(ChildModel, [ParentModel])


def test_check_if_allowed_subtype_rejects_a_parent():
    with pytest.raises(ValueError, match="is not an allowed subclass"):
        TypeCheck.checkIfAllowedSubType(ParentModel, [ChildModel])


def test_check_if_allowed_instance_accepts_a_child():
    TypeCheck.checkIfAllowedInstance(ChildModel(name="Bob", age=25), [ParentModel])


def test_check_if_allowed_instance_rejects_a_parent():
    with pytest.raises(ValueError, match="is not an allowed instance"):
        TypeCheck.checkIfAllowedInstance(ParentModel(name="Alice"), [ChildModel])


def test_check_if_subclass_rejects_the_wrong_direction():
    TypeCheck.checkIfSubclass(ChildModel, ParentModel)

    with pytest.raises(ValueError, match="is not a subclass"):
        TypeCheck.checkIfSubclass(ParentModel, ChildModel)


def test_check_if_instance_rejects_the_wrong_class():
    parent = ParentModel(name="Test")
    TypeCheck.checkIfInstance(parent, ParentModel)

    with pytest.raises(ValueError, match="is not an instance"):
        TypeCheck.checkIfInstance(parent, ChildModel)


@pytest.mark.parametrize("prefix", ["python:", "python://"])
def test_import_type_accepts_a_python_uri(prefix):
    assert TypeCheck.importType(f"{prefix}pyswark.lib.pydantic.base.BaseModel") is base.BaseModel


def test_import_type_raises_file_not_found_for_unknown_path():
    with pytest.raises(FileNotFoundError, match="no_such_module.Thing"):
        TypeCheck.importType("no_such_module.Thing")


def test_import_type_sees_the_new_class_after_a_reload(tmp_path, monkeypatch):
    (tmp_path / "mixin_reload_target.py").write_text("class Thing:\n    pass\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    try:
        first = TypeCheck.importType("mixin_reload_target.Thing")
        module = importlib.reload(sys.modules["mixin_reload_target"])

        assert TypeCheck.importType("mixin_reload_target.Thing") is module.Thing
        assert module.Thing is not first
    finally:
        sys.modules.pop("mixin_reload_target", None)
