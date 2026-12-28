from datetime import datetime

import pytest
from pyswark.lib.pydantic import BaseModel, registry, ser_des


class Payload(BaseModel):
    __MODEL_URI__ = "pyswark.test.versioned.X"
    x: int


class X(Payload):
    __VERSION__ = 0

    def v0_method(self) -> str:
        return "v0"


class X_v1(Payload):
    __VERSION__ = 1

    def v1_method(self) -> str:
        return "v1"


class X_v2(X):
    __VERSION__ = 2

    def v2_method(self) -> str:
        return "v2"


class WithExplicitModelUri(BaseModel):
    __MODEL_URI__ = "pyswark.test.explicit.AnchorModel"
    __VERSION__ = 0
    value: str


class WithExplicitModelUriV1(BaseModel):
    __MODEL_URI__ = "pyswark.test.explicit.AnchorModel"
    __VERSION__ = 1
    value: str


class NestedChild(BaseModel):
    label: str


class VersionedParent(BaseModel):
    __VERSION__ = 0
    createdAt: datetime
    child: NestedChild


class ClasspathModel(BaseModel):
    __VERSION__ = 0
    x: int


class ClasspathModelV2(ClasspathModel):
    __VERSION__ = 2


def test_anchor_defaults_to_latest_version():
    instance = X(x=1)
    assert isinstance(instance, X_v2)
    assert instance.version == 2
    assert instance.v2_method() == "v2"


def test_anchor_explicit_version_zero():
    instance = X(x=1, version=0)
    assert isinstance(instance, X)
    assert instance.version == 0


def test_round_trip_v0_v1_v2():
    model_uri = X.getModelUri()
    cases = [
        (X(x=1, version=0), 0, "v0_method", "v0"),
        (X_v1(x=2), 1, "v1_method", "v1"),
        (X_v2(x=3), 2, "v2_method", "v2"),
    ]
    for instance, expected_version, method_name, expected_method in cases:
        payload = instance.toDict()
        assert payload["model"] == model_uri
        assert payload["contents"]["version"] == expected_version
        restored = BaseModel.fromJson(instance.toJson())
        assert type(restored) is type(instance)
        assert getattr(restored, method_name)() == expected_method
        assert restored == instance


def test_get_versions_same_for_family():
    expected = {
        0: f"{X.__module__}.{X.__qualname__}",
        1: f"{X_v1.__module__}.{X_v1.__qualname__}",
        2: f"{X_v2.__module__}.{X_v2.__qualname__}",
    }
    assert X.getVersions() == expected
    assert X_v1.getVersions() == expected
    assert X_v2.getVersions() == expected
    assert registry.anchor(X.getModelUri()) is X


def test_clone_as_version_and_latest():
    original = X(x=1, version=0)
    assert original.v0_method() == "v0"

    as_v1 = original.cloneAsVersion(version=1)
    assert isinstance(as_v1, X_v1)
    assert as_v1.x == 1
    assert as_v1.v1_method() == "v1"

    as_v2 = original.cloneAsVersionLatest()
    assert isinstance(as_v2, X_v2)
    assert as_v2.x == 1
    assert as_v2.v2_method() == "v2"


def test_construct_with_explicit_version():
    instance = X(x=1, version=2)
    assert isinstance(instance, X_v2)
    assert instance.v2_method() == "v2"


def test_missing_version_in_envelope_defaults_to_v0():
    envelope = {"model": X.getModelUri(), "contents": {"x": 7}}
    restored = BaseModel.fromDict(envelope)
    assert isinstance(restored, X)
    assert restored.x == 7
    assert restored.version == 0


def test_unknown_version_raises():
    model_uri = X.getModelUri()
    envelope = {"model": model_uri, "contents": {"version": 99, "x": 1}}
    with pytest.raises(ValueError, match=model_uri):
        BaseModel.fromDict(envelope)


def test_mismatched_explicit_version_raises():
    with pytest.raises(ValueError, match="expects version 1"):
        X_v1.model_validate({"x": 1, "version": 0})


def test_get_model_uri_is_shared_and_hides_the_sibling_name():
    model_uri = X.getModelUri()
    assert model_uri == Payload.__MODEL_URI__
    assert X_v1.getModelUri() == model_uri
    assert X_v2.getModelUri() == model_uri
    assert "X_v1" not in X_v1.getModelUri()
    assert X_v1.isVersioned()
    assert not NestedChild.isVersioned()


def test_sibling_shares_model_uri_through_the_common_base():
    assert X_v1.getModelUri() == Payload.__MODEL_URI__
    restored = X.fromJson(X_v1(x=5).toJson())
    assert isinstance(restored, X_v1)
    assert restored.x == 5


def test_explicit_model_uri_on_anchor():
    original = WithExplicitModelUri(value="a")
    assert isinstance(original, WithExplicitModelUriV1)
    payload = original.toDict()
    assert payload["model"] == WithExplicitModelUri.__MODEL_URI__
    assert payload["contents"]["version"] == 1
    assert WithExplicitModelUriV1.getModelUri() == WithExplicitModelUri.__MODEL_URI__
    restored = BaseModel.fromJson(WithExplicitModelUriV1(value="b").toJson())
    assert isinstance(restored, WithExplicitModelUriV1)


def test_classpath_fallback_without_model_uri():
    expected = f"{ClasspathModel.__module__}.{ClasspathModel.__qualname__}"
    assert ClasspathModel.getModelUri() == expected
    assert ClasspathModelV2.getModelUri() == expected
    assert isinstance(ClasspathModel(x=1), ClasspathModelV2)


def test_versioned_parent_with_unversioned_nested_child():
    original = VersionedParent(
        createdAt=datetime(2026, 5, 11, 7, 0, 0),
        child=NestedChild(label="nested"),
    )
    restored = VersionedParent.fromJson(original.toJson())
    assert restored == original
    assert isinstance(restored.child, NestedChild)


def test_ser_des_round_trip():
    original = X_v1(x=5)
    restored = ser_des.fromJson(ser_des.toJson(original))
    assert restored == original
    assert isinstance(restored, X_v1)


def test_register_replaces_same_class_path_on_notebook_rerun():
    model_uri = X.getModelUri()
    assert registry.get(model_uri, 0) is X

    class XNotebook(Payload):
        __module__ = X.__module__
        __qualname__ = X.__qualname__
        __VERSION__ = 0

    try:
        assert registry.get(model_uri, 0) is XNotebook
    finally:
        registry.register(model_uri, 0, X)


def test_duplicate_version_registration_raises():
    model_uri = X.getModelUri()
    with pytest.raises(ValueError, match=model_uri):

        class DuplicateV1(Payload):
            __VERSION__ = 1


def test_sibling_without_shared_uri_or_anchor_raises():
    class Anchor(BaseModel):
        __VERSION__ = 0
        x: int

    with pytest.raises(TypeError, match="version anchor"):

        class Sibling(BaseModel):
            __VERSION__ = 1
            x: int
