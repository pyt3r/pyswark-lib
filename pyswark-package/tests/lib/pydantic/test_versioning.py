import textwrap
from datetime import datetime

import pytest
from pydantic import ValidationError
from pyswark.lib.pydantic import BaseModel, registry, ser_des

from lib.helpers import drop_modules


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


@pytest.mark.parametrize(
    ("factory", "expected_version", "method_name", "expected_method"),
    [
        (lambda: X(x=1, version=0), 0, "v0_method", "v0"),
        (lambda: X_v1(x=2), 1, "v1_method", "v1"),
        (lambda: X_v2(x=3), 2, "v2_method", "v2"),
    ],
    ids=["v0", "v1", "v2"],
)
def test_round_trip_v0_v1_v2(factory, expected_version, method_name, expected_method):
    instance = factory()
    model_uri = X.getModelUri()

    payload = instance.toDict()
    restored = BaseModel.fromJson(instance.toJson())

    assert payload["model"] == model_uri
    assert payload["contents"]["version"] == expected_version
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
    as_v2 = original.cloneAsVersionLatest()

    assert isinstance(as_v1, X_v1)
    assert as_v1.x == 1
    assert as_v1.v1_method() == "v1"
    assert isinstance(as_v2, X_v2)
    assert as_v2.x == 1
    assert as_v2.v2_method() == "v2"


def test_construct_with_explicit_version():
    instance = X(x=1, version=2)

    assert isinstance(instance, X_v2)
    assert instance.v2_method() == "v2"


def test_constructing_an_unknown_version_raises():
    with pytest.raises(ValidationError, match="Unknown version 99"):
        X(x=1, version=99)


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
    assert X.getUri() == model_uri
    assert X_v1.getModelUri() == model_uri
    assert X_v2.getModelUri() == model_uri
    assert "X_v1" not in X_v1.getModelUri()
    assert X_v1.isVersioned()
    assert X.isVersionedFamily()
    assert X.getImplementationClass(1) is X_v1
    assert X.getLatestImplementationClass() is X_v2
    assert not NestedChild.isVersioned()


def test_sibling_shares_model_uri_through_the_common_base():
    assert X_v1.getModelUri() == Payload.__MODEL_URI__

    restored = X.fromJson(X_v1(x=5).toJson())

    assert isinstance(restored, X_v1)
    assert restored.x == 5


def test_explicit_model_uri_on_anchor():
    original = WithExplicitModelUri(value="a")

    payload = original.toDict()
    restored = BaseModel.fromJson(WithExplicitModelUriV1(value="b").toJson())

    assert isinstance(original, WithExplicitModelUriV1)
    assert payload["model"] == WithExplicitModelUri.__MODEL_URI__
    assert payload["contents"]["version"] == 1
    assert WithExplicitModelUriV1.getModelUri() == WithExplicitModelUri.__MODEL_URI__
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


def test_unknown_family_lookup_raises():
    with pytest.raises(ValueError, match="not registered"):
        registry.versions("pyswark.test.missing.Family")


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


class Shape(BaseModel):
    __VERSION__ = 0
    side: int


class ShapeV1(Shape):
    __VERSION__ = 1
    color: str = "red"


class ShapeV2(BaseModel):
    __MODEL_URI__ = Shape.getModelUri()
    __VERSION__ = 2
    sides: list[int]
    drawnAt: datetime = datetime(2026, 5, 11, 7, 0, 0)


class Canvas(BaseModel):
    main: Shape
    shapes: list[Shape] = []
    byName: dict[str, Shape] = {}
    spare: Shape | None = None


class StrictCanvas(BaseModel):
    main: ShapeV1


class Tree(BaseModel):
    __VERSION__ = 0
    children: list["Tree"] = []


class TreeV1(Tree):
    __VERSION__ = 1
    label: str = "leaf"


class TreeV2(BaseModel):
    __MODEL_URI__ = Tree.getModelUri()
    __VERSION__ = 2
    children: list[Tree] = []
    label: str = "branch"


def _shapes():
    return [Shape(side=1, version=0), ShapeV1(side=2, color="blue"), ShapeV2(sides=[3, 4])]


@pytest.mark.parametrize("version, expected", [(None, "Cold"), (0, "Cold"), (1, "ColdV1")])
def test_first_load_imports_module_and_resolves_version(tmp_path, monkeypatch, version, expected):
    module = f"pyswark_cold_start_{version}"
    (tmp_path / f"{module}.py").write_text(
        textwrap.dedent(
            """
            from pyswark.lib.pydantic import BaseModel

            class Cold(BaseModel):
                __VERSION__ = 0
                x: int

            class ColdV1(Cold):
                __VERSION__ = 1
            """
        )
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    uri = f"{module}.Cold"
    contents = {"x": 1} if version is None else {"x": 1, "version": version}
    assert not registry.is_registered(uri)

    try:
        restored = ser_des.fromDict({"model": uri, "contents": contents})
        assert type(restored).__name__ == expected
    finally:
        drop_modules(module)


def test_first_load_rejects_unknown_version(tmp_path, monkeypatch):
    module = "pyswark_cold_start_unknown"
    (tmp_path / f"{module}.py").write_text(
        "from pyswark.lib.pydantic import BaseModel\nclass Cold(BaseModel):\n    __VERSION__ = 0\n"
    )
    monkeypatch.syspath_prepend(str(tmp_path))

    try:
        with pytest.raises(ValueError, match="Unknown version 9"):
            ser_des.fromDict({"model": f"{module}.Cold", "contents": {"version": 9}})
    finally:
        drop_modules(module)


@pytest.mark.parametrize("index", [0, 1, 2])
def test_nested_family_members_round_trip(index):
    shapes = _shapes()
    canvas = Canvas(
        main=shapes[index],
        shapes=shapes,
        byName={str(i): shape for i, shape in enumerate(shapes)},
        spare=shapes[index],
    )

    contents = canvas.toDict()["contents"]
    assert contents["main"] == shapes[index].model_dump(mode="json")
    assert contents["shapes"] == [s.model_dump(mode="json") for s in shapes]

    for restored in (
        Canvas.fromJson(canvas.toJson()),
        Canvas.model_validate_json(canvas.model_dump_json()),
    ):
        assert restored == canvas
        assert type(restored.main) is type(shapes[index])
        assert type(restored.spare) is type(shapes[index])
        assert [type(s) for s in restored.shapes] == [Shape, ShapeV1, ShapeV2]
        assert [type(s) for s in restored.byName.values()] == [Shape, ShapeV1, ShapeV2]


def test_nested_serialization_keeps_dump_options():
    canvas = Canvas(main=ShapeV2(sides=[1]), spare=ShapeV1(side=2))

    included = canvas.model_dump(include={"main": {"sides"}, "spare": {"color"}})
    excluded = canvas.model_dump(exclude_defaults=True, exclude={"main": {"sides"}})

    assert included == {"main": {"sides": [1]}, "spare": {"color": "red"}}
    assert excluded == {"main": {"version": 2}, "spare": {"version": 1, "side": 2}}


def test_nested_missing_version_defaults_to_v0():
    canvas = Canvas.model_validate({"main": {"side": 1}, "shapes": [{"side": 2, "version": None}]})

    assert type(canvas.main) is Shape
    assert canvas.main.version == 0
    assert type(canvas.shapes[0]) is Shape


@pytest.mark.parametrize("version", [99, [1]])
def test_nested_unknown_version_raises(version):
    with pytest.raises(ValidationError, match="Unknown version"):
        Canvas.model_validate({"main": {"side": 1, "version": version}})


def test_nested_field_rejects_other_families():
    with pytest.raises(ValidationError):
        Canvas(main=X_v1(x=1))


def test_nested_field_rejects_an_unversioned_model():
    with pytest.raises(ValidationError):
        Canvas(main=NestedChild(label="nope"))


def test_field_typed_as_later_version_stays_strict():
    assert type(StrictCanvas(main=ShapeV1(side=1)).main) is ShapeV1
    with pytest.raises(ValidationError, match="expects version 1"):
        StrictCanvas.model_validate({"main": {"side": 1, "version": 0}})
    with pytest.raises(ValidationError):
        StrictCanvas(main=ShapeV2(sides=[1]))


def test_anchor_model_validate_routes_by_version():
    assert type(Shape.model_validate({"side": 1})) is Shape
    assert type(Shape.model_validate({"side": 1, "version": 1})) is ShapeV1
    assert type(Shape.model_validate({"sides": [1], "version": 2})) is ShapeV2
    assert Shape(side=1, version=0).model_dump() == {"version": 0, "side": 1}


def test_clone_as_version_targets_the_requested_class():
    assert type(X_v2(x=1).cloneAsVersion(0)) is X
    with pytest.raises(ValidationError):
        Shape(side=1, version=0).cloneAsVersion(2)


def test_recursive_family_round_trip():
    tree = Tree(
        version=0,
        children=[
            TreeV1(children=[TreeV2(children=[TreeV1(label="deep")])]),
            Tree(version=0, children=[TreeV2()]),
        ],
    )

    contents = tree.toDict()["contents"]
    restored = Tree.fromJson(tree.toJson())

    assert contents["children"][0]["children"][0]["children"][0]["label"] == "deep"
    assert contents["children"][1]["children"][0]["label"] == "branch"
    assert restored == tree
    assert type(restored.children[0].children[0].children[0]) is TreeV1


@pytest.mark.parametrize("mode", ["validation", "serialization"])
def test_json_schema_generation(mode):
    assert "side" in Shape.model_json_schema(mode=mode)["properties"]
    canvas = Canvas.model_json_schema(mode=mode)
    assert "side" in canvas["$defs"]["Shape"]["properties"]
    tree = Tree.model_json_schema(mode=mode)
    assert "children" in tree["$defs"]["Tree"]["properties"]


def test_unversioned_schema_is_not_wrapped():
    assert NestedChild.__pydantic_core_schema__["type"] == "model"
    assert ShapeV1.__pydantic_core_schema__["type"] == "model"
