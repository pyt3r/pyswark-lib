from enum import Enum as StdEnum

import pytest
from pyswark.lib.enum import Enum


class Status(Enum):
    ACTIVE = 1
    INACTIVE = 0


def test_isinstance_matches_this_enum_and_the_stdlib():
    class Plain(StdEnum):
        A = 1

    assert isinstance(Status.ACTIVE, Enum)
    assert not isinstance(Plain.A, Enum)
    assert isinstance(Status.ACTIVE, StdEnum)
    assert isinstance(Plain.A, StdEnum)


def test_as_dict_is_name_to_value():
    assert Status.asDict() == {"ACTIVE": 1, "INACTIVE": 0}


def test_create_dynamically_sanitizes_names():
    created = Enum.createDynamically({"a": 1, "123 this is my variable name": 2}, "Numbers")

    assert created.a.value == 1
    assert created._123_this_is_my_variable_name.value == 2
    assert created.__name__ == "Numbers"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", "_"),
        ("!!!", "_"),
        ("__foo", "_foo"),
        ("___bar", "_bar"),
    ],
    ids=["empty", "punctuation", "dunder", "triple"],
)
def test_create_dynamically_rewrites_unusable_names(raw, expected):
    created = Enum.createDynamically({raw: 1})

    assert getattr(created, expected).value == 1


def test_create_dynamically_rejects_names_that_collapse():
    with pytest.raises(ValueError, match="_123_foo"):
        Enum.createDynamically({"123 foo": 1, "_123_foo": 2})


def test_as_python_code_round_trips():
    code = Status.asPythonCode()

    namespace: dict[str, object] = {}
    exec(code, namespace)
    rebuilt = namespace["MyStatus"]

    assert rebuilt.ACTIVE.value == 1
    assert rebuilt.INACTIVE.value == 0


def test_as_python_code_for_an_empty_enum_uses_pass():
    class Empty(Enum):
        pass

    code = Empty.asPythonCode()

    assert "    pass\n" in code
