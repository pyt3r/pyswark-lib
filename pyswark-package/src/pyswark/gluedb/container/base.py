"""Shared behavior for containers: directories of named slots."""

from __future__ import annotations

import abc
import os
import shutil
from collections.abc import Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, ClassVar, Self

from pydantic import field_validator, model_validator

from pyswark.core import _compat
from pyswark.core.models.body import Body
from pyswark.core.models.info import Info
from pyswark.core.models.record import Record
from pyswark.gluedb import hub
from pyswark.gluedb.models.iomodel import IoModel
from pyswark.lib.pydantic import base


def _stem(name: str | os.PathLike[str]) -> str:
    """Return the part of a file name before its first dot."""
    return Path(name).name.partition(".")[0]


def _hub_path(path: Path) -> Path:
    return path / f"{_stem(path)}.db"


def _record(name: str, link: IoModel) -> Record:
    return Record(info=Info(name=name), body=Body(model=link))


class Base(base.BaseModel):
    """A directory whose ``<name>.db`` catalog lists its slots."""

    path: Path
    ioHub: hub.IoHub | None = None
    ioName: str | None = None
    ioHubPath: Path | None = None

    @model_validator(mode="before")
    @classmethod
    def _drop_legacy(cls, data: Any) -> Any:
        if isinstance(data, dict) and "ioFileName" in data:
            data = {k: v for k, v in data.items() if k != "ioFileName"}
        return data

    @field_validator("path", mode="before")
    @classmethod
    def _path(cls, path):
        return Path(path) if isinstance(path, str) else path

    @model_validator(mode="after")
    def _after(self):
        self.validate()
        return self

    def validate(self):
        self.ioName = _stem(self.path)
        self.ioHubPath = _hub_path(self.path)

        found = self.getDirNames()
        dupes = sorted({name for name in found if found.count(name) > 1})
        if dupes:
            raise ValueError(f"Invalid Container for {self.path}, duplicate names found: {dupes}")

        self.ioHub = self._open_hub()
        if self.ioHub is None:
            raise ValueError(
                f"Invalid Container for {self.path}, {self.ioName} not found in {found}"
            )
        extra = sorted(set(found) - {self.ioName} - set(self.ioHub.names()))
        if extra:
            raise ValueError(f"Invalid Container for {self.path}, extra names found: {extra}")

    def _open_hub(self) -> hub.IoHub | None:
        given, target = self.ioHub, self.ioHubPath
        if given is None:
            return hub.IoHub.open(target) if target.exists() else None
        if given.catalogPath is not None and target.exists():
            if Path(given.catalogPath).resolve() == target.resolve():
                return given
        records = list(given.records)
        opened = hub.IoHub.open(target)
        opened.put_many(records)
        given.close()
        return opened

    def getDirNames(self):
        hub_file = _hub_path(self.path).name
        return [
            _stem(e.name)
            for e in self.path.iterdir()
            if not e.name.startswith(".")
            and not e.name.endswith(("-shm", "-wal"))
            and e.name != hub_file
        ]

    def tree(self):
        """Print the container tree using box-drawing characters."""
        print(f"{self.path.name}/")
        self._tree(self.path, prefix="")

    @classmethod
    def _tree(cls, path, prefix=""):
        entries = sorted(path.iterdir(), key=lambda e: (not e.is_dir(), e.name))
        for idx, entry in enumerate(entries):
            is_last = idx == len(entries) - 1
            branch = "└── " if is_last else "├── "
            suffix = "/" if entry.is_dir() else ""
            print(f"{prefix}{branch}{entry.name}{suffix}")
            if entry.is_dir():
                cls._tree(entry, prefix=f"{prefix}{'    ' if is_last else '│   '}")

    def validateContainerName(self, reservedNames: list[str]):
        name = _stem(self.path)
        if name in reservedNames:
            raise ValueError(f"{name=} is reserved")

    # -- slots

    def _link(self, name: str) -> IoModel:
        """Return the link for slot *name*, resolved inside this directory."""
        link = self.ioHub.get_model(name)
        return link.model_copy(update={"uri": str(self.path / link.uri), "target": None})

    def _has(self, name: str) -> bool:
        return name in self.ioHub

    def _root_slot_path(self, name: str) -> Path:
        return self.path / self.ioHub.get_model(name).uri

    def slot_path(self, name: str) -> Path:
        """Return the file or directory behind slot *name*."""
        return self._root_slot_path(name)

    def _register(self, slots: Mapping[str, Mapping[str, Any]]) -> None:
        """Add or update slots, given as ``{filename: IoModel settings}``, in one transaction."""
        if not slots:
            return
        with self.ioHub.transaction():
            records = []
            for filename, settings in slots.items():
                name = _stem(filename)
                existing = self.ioHub.get(name)
                saved = existing.to_model().model_dump() if existing is not None else {}
                records.append(_record(name, IoModel(**{**saved, **settings, "uri": filename})))
            self.ioHub.put_many(records)

    def _ensure(self, filenames: Iterable[str]) -> None:
        """Add the slots that are missing, in one transaction."""
        existing = set(self.ioHub.names())
        missing = [f for f in filenames if _stem(f) not in existing]
        if missing:
            self.ioHub.post_many(_record(_stem(f), IoModel(uri=f)) for f in missing)

    # -- lifecycle

    def _children(self) -> Iterable[Base | None]:
        return ()

    def close(self) -> None:
        """Release the database connections of this container and its children."""
        for child in self._children():
            if child is not None:
                child.close()
        if self.ioHub is not None:
            self.ioHub.close()

    def tear_down(self) -> None:
        """Close this container and remove its directory from disk."""
        self.close()
        shutil.rmtree(self.path, ignore_errors=True)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()

    tearDown = _compat.forward("tear_down", "tearDown")


class BaseContainer(Base):
    """A container of named values. Subclasses define how values are reached."""

    MAX_WORKERS: ClassVar[int] = 10
    _RESERVED: ClassVar[tuple[str, ...]] = ()
    _LAYOUT: ClassVar[tuple[str, ...]] = ()

    @field_validator("path", mode="before")
    @classmethod
    def _path_after(cls, path):
        path = Path(path)
        if not path.exists():
            raise ValueError(f"Container path {path} does not exist")
        if not path.is_dir():
            raise ValueError(f"Container path {path} is not a directory")
        return path

    @classmethod
    def create(cls, path: str | os.PathLike[str]) -> Self:
        """Create the container at *path*, or open the one already there."""
        path = Path(path)
        if _stem(path) in cls._RESERVED:
            raise ValueError(f"name={_stem(path)!r} is reserved")
        path.mkdir(parents=True, exist_ok=True)
        with hub.IoHub.open(_hub_path(path)) as created:
            existing = set(created.names())
            created.post_many(
                _record(_stem(f), IoModel(uri=f)) for f in cls._LAYOUT if _stem(f) not in existing
            )
            return cls._created(path, created)

    @classmethod
    def _created(cls, path: Path, created: hub.IoHub) -> Self:
        return cls(path=path, ioHub=created)

    @classmethod
    def getThreadPoolExecutor(cls):
        return ThreadPoolExecutor(max_workers=cls.MAX_WORKERS)

    @abc.abstractmethod
    def names(self) -> list[str]:
        """Return the slot names."""

    @abc.abstractmethod
    def extract(self, name: str) -> Any:
        """Return the value stored in slot *name*."""

    @abc.abstractmethod
    def post(self, obj: Any, name: str) -> None:
        """Store *obj* in slot *name*."""

    def __contains__(self, name: str) -> bool:
        return self._has(name)

    def postWithThreadPoolExecutor(self, payload, executor):
        """Post many objects at once and return their futures."""
        return [executor.submit(self.post, obj, name) for name, obj in payload.items()]

    getNames = _compat.forward("names", "getNames")
