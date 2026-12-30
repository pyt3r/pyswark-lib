import json
import threading

import pytest
from pyswark.core.io import api
from pyswark.util.file_lock import FileLock, atomicWrite, catalogLock, fileLock


def test_file_lock_returns_same_instance_per_path(tmp_path):
    path = tmp_path / "x.lock"

    first = fileLock(path)
    second = fileLock(str(path))

    assert first is second


def test_reentrant_same_thread(tmp_path):
    lock = fileLock(tmp_path / "r.lock")

    with lock:
        with lock:
            assert (tmp_path / "r.lock").exists()


def test_lock_creates_missing_parent_directories(tmp_path):
    lock_path = tmp_path / "nested" / "dir" / "n.lock"

    with FileLock(lock_path):
        assert lock_path.exists()


def test_serialises_threads_within_process(tmp_path):
    lock = fileLock(tmp_path / "serial.lock")
    holder_in = threading.Event()
    release_holder = threading.Event()
    waiter_got = threading.Event()

    def holder():
        with lock:
            holder_in.set()
            release_holder.wait()

    def waiter():
        holder_in.wait()
        with lock:
            waiter_got.set()

    holder_thread = threading.Thread(target=holder)
    waiter_thread = threading.Thread(target=waiter)
    holder_thread.start()
    assert holder_in.wait(timeout=1)
    waiter_thread.start()

    blocked = not waiter_got.wait(timeout=0.1)
    release_holder.set()
    holder_thread.join(timeout=1)
    waiter_thread.join(timeout=1)

    assert blocked
    assert waiter_got.is_set()


def test_exception_inside_lock_releases_it(tmp_path):
    lock = fileLock(tmp_path / "err.lock")

    with pytest.raises(RuntimeError, match="boom"):
        with lock:
            raise RuntimeError("boom")

    acquired = threading.Event()

    def other():
        with lock:
            acquired.set()

    thread = threading.Thread(target=other)
    thread.start()
    thread.join(timeout=1)

    assert acquired.is_set()


def test_atomic_write_replaces_target(tmp_path):
    target = tmp_path / "config.json"
    atomicWrite({"a": 1}, target)
    assert json.loads(target.read_text()) == {"a": 1}

    atomicWrite({"a": 2}, target)

    assert json.loads(target.read_text()) == {"a": 2}


def test_atomic_write_creates_missing_parent_directories(tmp_path):
    target = tmp_path / "sub" / "dir" / "config.json"

    atomicWrite({"a": 1}, target)

    assert json.loads(target.read_text()) == {"a": 1}


def test_atomic_write_leaves_no_temp_file(tmp_path):
    target = tmp_path / "config.json"

    atomicWrite({"a": 1}, target)

    leftovers = [path.name for path in tmp_path.iterdir() if path.name != target.name]
    assert leftovers == []


def test_failed_write_keeps_the_original_and_removes_the_temp(tmp_path):
    target = tmp_path / "keep.json"
    atomicWrite({"a": 1}, target)

    with pytest.raises(TypeError, match="not JSON serializable"):
        atomicWrite({"a": object()}, target)

    assert json.loads(target.read_text()) == {"a": 1}
    leftovers = [path.name for path in tmp_path.iterdir() if path.name != target.name]
    assert leftovers == []


def test_failed_write_before_the_temp_exists_still_raises(tmp_path, monkeypatch):
    target = tmp_path / "keep.json"
    atomicWrite({"a": 1}, target)

    def boom(*args, **kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr(api, "write", boom)

    with pytest.raises(RuntimeError, match="disk full"):
        atomicWrite({"a": 2}, target)

    assert json.loads(target.read_text()) == {"a": 1}


def test_unknown_extension_needs_an_explicit_handler(tmp_path):
    target = tmp_path / "notes.xyz"

    with pytest.raises(ValueError, match="Handler not found"):
        atomicWrite("hello", target)

    atomicWrite("hello", target, datahandler="TEXT")

    assert target.read_text() == "hello"


def test_explicit_handler_writes_a_path_without_an_extension(tmp_path):
    target = tmp_path / "payload"

    atomicWrite({"c": 3}, target, datahandler="JSON")

    assert json.loads(target.read_text()) == {"c": 3}


def test_catalog_lock_file_lives_in_a_subdir(tmp_path):
    catalog = tmp_path / "X.db"
    catalog.write_text("{}")

    with catalogLock(catalog):
        lock_dir = tmp_path / ".pyswark-locks"
        assert lock_dir.exists()
        assert (lock_dir / "X.db.lock").exists()


def test_catalog_lock_accepts_a_string_path(tmp_path):
    catalog = tmp_path / "Y.db"
    catalog.write_text("{}")

    with catalogLock(str(catalog)):
        assert (tmp_path / ".pyswark-locks" / "Y.db.lock").exists()
