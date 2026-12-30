from enum import Enum as StdEnum

import pytest
from pyswark.lib.aenum import Alias, AliasEnum, AliasEnumError
from pyswark.lib.enum import Enum


class MixedBag(AliasEnum):
    A = 1
    B = 1, Alias("b")

    C = 1, 2
    D = 1, 2, Alias("d")

    E = (1, 2)
    F = (1, 2), Alias("f")

    G = [1, 2]
    H = [1, 2], Alias("h")

    ITEM = Alias("i")


class DuplicateEnum(StdEnum):
    C = (1, 2)
    E = (1, 2)


class DuplicateAliasEnum(AliasEnum):
    C = (1, 2)
    E = (1, 2)


def test_equal_values_stay_distinct_members():
    assert DuplicateEnum.C is DuplicateEnum.E
    assert DuplicateAliasEnum.C is not DuplicateAliasEnum.E
    assert DuplicateAliasEnum.C.value == DuplicateAliasEnum.E.value


@pytest.mark.parametrize(
    ("member", "expected"),
    [
        (MixedBag.A, "name=A, value=1, aliases=['A']"),
        (MixedBag.B, "name=B, value=1, aliases=['B', 'b']"),
        (MixedBag.C, "name=C, value=(1, 2), aliases=['C']"),
        (MixedBag.D, "name=D, value=(1, 2), aliases=['D', 'd']"),
        (MixedBag.E, "name=E, value=(1, 2), aliases=['E']"),
        (MixedBag.F, "name=F, value=(1, 2), aliases=['F', 'f']"),
        (MixedBag.G, "name=G, value=[1, 2], aliases=['G']"),
        (MixedBag.H, "name=H, value=[1, 2], aliases=['H', 'h']"),
        (MixedBag.ITEM, "name=ITEM, value=None, aliases=['ITEM', 'i']"),
    ],
    ids=[
        "int",
        "int-alias",
        "pair",
        "pair-alias",
        "tuple",
        "tuple-alias",
        "list",
        "list-alias",
        "bare",
    ],
)
def test_member_repr_shows_parsed_value_and_aliases(member, expected):
    assert repr(member) == expected


def test_alias_accepts_a_list_of_names():
    alias = Alias(["web", "www"])

    assert alias.valueset == frozenset({"web", "www"})
    assert "web" in repr(alias)


def test_duplicate_alias_raises():
    with pytest.raises(AliasEnumError, match="duplicate alias"):

        class Settings(AliasEnum):
            A = 1
            dupe = A, Alias("A", "a")


def test_get_finds_name_alias_and_member():
    assert MixedBag.get("B") is MixedBag.B
    assert MixedBag.get("b") is MixedBag.B
    assert MixedBag.get(MixedBag.B) is MixedBag.B
    assert MixedBag.get("i") is MixedBag.ITEM
    with pytest.raises(AliasEnumError, match="missing"):
        MixedBag.get("missing")


def test_try_get_returns_the_default():
    assert MixedBag.tryGet("missing", "fallback") == "fallback"
    assert MixedBag.tryGet("f") is MixedBag.F


def test_to_mapping_includes_aliases():
    mapping = MixedBag.toMapping()

    assert mapping["b"] == 1
    assert mapping["d"] == (1, 2)
    assert mapping["i"] is None
    assert MixedBag.toMapping(attr="name")["h"] == "H"


def test_duplicate_values_are_not_a_single_lookup():
    with pytest.raises(ValueError):
        MixedBag(1)


class Protocol(AliasEnum):
    HTTP = 80, Alias("http", "web")
    SSH = 22


def test_call_finds_a_value_that_belongs_to_one_member():
    assert Protocol(80) is Protocol.HTTP
    assert Protocol(22) is Protocol.SSH
    assert Protocol.get("web") is Protocol.HTTP


def test_create_dynamically_and_as_python_code():
    created = AliasEnum.createDynamically({"a": 1, "123 this is my variable name": 2})

    assert created.a.value == 1
    assert created._123_this_is_my_variable_name.value == 2
    code = created.asPythonCode()
    assert code.startswith("from pyswark.lib.aenum import AliasEnum\n")
    namespace: dict[str, object] = {}
    exec(code, namespace)
    rebuilt = namespace["MyAliasEnum"]
    assert rebuilt.a.value == 1


def test_isinstance_relationships():
    class LocalEnum(Enum):
        A = 1

    class LocalAliasEnum(AliasEnum):
        A = 1, Alias("a", "A")

    class LocalStdEnum(StdEnum):
        A = 1

    assert isinstance(LocalEnum.A, Enum)
    assert not isinstance(LocalAliasEnum.A, Enum)
    assert not isinstance(LocalStdEnum.A, Enum)
    assert isinstance(LocalEnum.A, StdEnum)
    assert isinstance(LocalAliasEnum.A, StdEnum)
    assert isinstance(LocalStdEnum.A, StdEnum)
