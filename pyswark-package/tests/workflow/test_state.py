import pytest
from pyswark.lib.pydantic import base
from pyswark.workflow.executable.executable import Executable
from pyswark.workflow.state import State, StateFromContainer, StateWithGlueDb

from workflow.executable.helpers import ModelD, buildExecutableContainer


class Payload(base.BaseModel):
    v: int


def test_create_builds_state_instance():
    created = State.create(backend={"x": 10}, mutable=True)

    assert isinstance(created, State)
    assert created.extract("x") == 10
    assert created.mutable


def test_extract_returns_value():
    state = State(backend={"a": 1, "b": 2})

    assert state.extract("a") == 1


def test_post_disallows_mutation_when_immutable():
    state = State(backend={"a": 1}, mutable=False)

    with pytest.raises(ValueError, match="Cannot mutate key"):
        state.post(3, name="a")


def test_post_allows_new_key_when_immutable():
    state = State(backend={"a": 1}, mutable=False)

    state.post(3, name="c")

    assert state.extract("c") == 3


def test_post_allows_mutation_when_mutable():
    state = State(backend={"a": 1}, mutable=True)

    state.post(10, name="a")

    assert state.extract("a") == 10


def test_delete_removes_key():
    state = State(backend={"a": 1, "b": 2}, mutable=True)

    state.delete("a")

    assert "a" not in state.backend


def test_get_names_returns_sorted_backend_keys():
    state = State(backend={"b": 2, "a": 1})

    assert state.getNames() == ["a", "b"]


def test_filter_returns_new_state_with_selected_names():
    state = State(backend={"a": 1, "b": 2}, mutable=False)

    filtered = state.filter(["a"])

    assert isinstance(filtered, State)
    assert filtered.backend == {"a": 1}
    assert filtered.mutable == state.mutable


def test_rename_returns_new_state_with_renamed_keys():
    state = State(backend={"a": 1, "b": 2}, mutable=False)

    renamed = state.rename({"a": "alpha", "b": "beta"})

    assert isinstance(renamed, State)
    assert renamed.backend == {"alpha": 1, "beta": 2}
    assert renamed.mutable == state.mutable


def test_state_with_gluedb_get_names_from_dict_init():
    state = StateWithGlueDb(backend={"b": 2, "a": 1})

    assert state.getNames() == ["a", "b"]


def test_state_with_gluedb_extract_post_and_delete():
    state = StateWithGlueDb(backend={"a": 1}, mutable=True)

    assert state.extract("a") == 1

    state.post(Payload(v=9), name="a")
    assert state.extract("a") == Payload(v=9)

    state.delete("a")
    assert "a" not in state


def test_state_from_container_filter_rename_and_delete(tmp_path):
    path = buildExecutableContainer(tmp_path)
    executable = Executable(path=path)
    executable.run()
    state = executable.acquireState()

    filtered = state.filter(["d", "missing"])
    renamed = state.rename({"d": "sum"})

    assert isinstance(filtered, StateFromContainer)
    assert filtered.getNames() == ["d"]
    assert renamed.extract("sum").d == 2235
    with pytest.raises(NotImplementedError, match="does not support delete"):
        state.delete("d")


def test_state_from_container_post_writes_output(tmp_path):
    path = buildExecutableContainer(tmp_path)
    executable = Executable(path=path)
    state = executable.acquireState()

    state.post(ModelD(d=1), name="d")

    assert executable.getStateContainer().outputs.extract("d") == ModelD(d=1)
