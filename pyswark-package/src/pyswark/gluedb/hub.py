"""Hubs group several GlueDb catalogs under names."""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pyswark.core import _compat, fsspec
from pyswark.core.models import _catalog_files as files
from pyswark.core.models.db import Name
from pyswark.core.models.uri import Uri
from pyswark.gluedb import db
from pyswark.gluedb.models.iomodel import IoModel


def _local_path(link: IoModel) -> Path | None:
    if link.transport or Uri.parse(link.uri).scheme not in ("file", "pyswark"):
        return None
    return Path(fsspec.resolve(link.uri)[1])


def _stamp(path: Path, live: bool) -> tuple | None:
    try:
        stat = os.stat(path)
    except OSError:
        return None
    # A live SQLite connection already sees other writers' changes.
    return (stat.st_ino,) if live else (stat.st_ino, stat.st_mtime_ns, stat.st_size)


@dataclass
class _Opened:
    contents: str
    link: IoModel | None
    path: Path | None
    stamp: tuple | None
    catalog: db.Base

    def is_current(self, contents: str) -> bool:
        if self.contents != contents:
            return False
        if self.catalog.catalogPath is None and self.catalog._store is None:
            return False  # someone closed it
        return self.path is None or _stamp(self.path, self.live) == self.stamp

    @property
    def live(self) -> bool:
        return self.catalog.catalogPath is not None


class IoHub(db.Db):
    """A catalog that holds only :class:`~pyswark.gluedb.models.iomodel.IoModel` links."""

    allowed_models = IoModel


class Hub(db.Db):
    """A catalog of named catalogs, stored inline or linked by URI.

    >>> hub = Hub()
    >>> _ = hub.post(db.Db(), name="config")
    >>> with hub.edit("config") as config:
    ...     _ = config.put(60, name="window")
    >>> hub.extract("config").extract("window")
    60
    """

    allowed_models = (IoModel, db.Base)

    def _opened(self) -> dict[str, _Opened]:
        cache = getattr(self, "_cache", None)
        if cache is None:
            cache = self._cache = {}
        return cache

    def extract_value(self, model: Any) -> db.Base:
        if isinstance(model, IoModel):
            path = _local_path(model)
            kind = files.choose(path, model.format) if path and _is_catalog_link(model) else None
            if kind in ("json", "yaml") and not model.options:
                model = db.Db.open(path, format=kind) if path.exists() else model.read()
            else:
                model = model.read()
        if not isinstance(model, db.Base):
            raise TypeError(f"Expected type={db.Base}, got type={type(model)}")
        return model

    def _entry(self, name: Name) -> tuple[str, _Opened]:
        key = self._key(name)
        record = self.get(key)
        cache = self._opened()
        entry = cache.get(key)
        if record is None:
            self._release(key)
            raise db.RecordNotFoundError(f"no catalog named {key!r} in this hub")
        contents = record.body.contents
        if entry is not None and entry.is_current(contents):
            return key, entry
        self._release(key)

        model = record.to_model()
        link = model if isinstance(model, IoModel) else None
        path = _local_path(link) if link is not None else None
        stamp = _stamp(path, live=False) if path is not None else None
        catalog = self.extract_value(model)
        catalog._storage()
        entry = _Opened(contents, link, path, stamp, catalog)
        if entry.live and stamp is not None:
            entry.stamp = stamp[:1]
        if link is None or path is not None:
            cache[key] = entry
        return key, entry

    def _release(self, key: str) -> None:
        entry = self._opened().pop(key, None)
        if entry is not None:
            entry.catalog.close()

    def extract(self, name: Name) -> db.Base:
        """Return the catalog called *name*.

        The hub reuses opened catalogs and reloads a file that changed. Use
        :meth:`edit` to change a catalog.
        """
        return self._entry(name)[1].catalog

    @contextmanager
    def edit(self, name: Name) -> Iterator[db.Base]:
        """Change the catalog called *name* and save it once on success.

        An error inside the block discards the changes.
        """
        key, entry = self._entry(name)
        with entry.catalog.transaction():
            yield entry.catalog
            if entry.link is None:
                entry.contents = self.put(entry.catalog, name=key).body.contents
            elif not entry.live:
                entry.link.write(entry.catalog, overwrite=True)
        if entry.path is not None:
            entry.stamp = _stamp(entry.path, entry.live)

    def write(self, data: db.Base, name: Name, *, overwrite: bool = False) -> None:
        """Write the catalog *data* to the file linked by *name*."""
        if not isinstance(data, db.Base):
            raise TypeError(f"Expected type={db.Base}, got type={type(data)}")
        super().write(data, name, overwrite=overwrite)
        self._release(self._key(name))

    def combined(self) -> db.Db:
        """Return a new catalog holding the records of every catalog in the hub."""
        new = db.Db()
        for name in self.names():
            new.merge(self.extract(name))
        return new

    def close(self) -> None:
        """Release this hub and every catalog it opened."""
        for key in list(self._opened()):
            self._release(key)
        super().close()

    toDb = _compat.forward("combined", "toDb")


def _is_catalog_link(link: IoModel) -> bool:
    if not link.format:
        return True
    try:
        files.choose(Path(link.uri), link.format)
    except ValueError:
        return False
    return True
