"""A flat container with one file per slot."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from pyswark.gluedb.container.base import BaseContainer, _stem


class SimpleContainer(BaseContainer):
    """A directory of named files, listed in ``<name>.db``.

    .. code-block:: text

        path/
        ├── container.db
        ├── ...
        └── ...
    """

    _OVERWRITE = False

    def add_slot(self, filename: str, obj: Any = None, **settings: Any) -> str:
        """Add a slot stored in *filename* and return its name.

        The name is the part of *filename* before the first dot. *obj*, when
        given, is stored right away. *settings* are
        :class:`~pyswark.gluedb.models.iomodel.IoModel` fields such as ``format``.
        """
        self._register({filename: settings})
        name = _stem(filename)
        if obj is not None:
            self.post(obj, name)
        return name

    def add_slots(self, filenames: Iterable[str], **settings: Any) -> None:
        """Add several empty slots in one transaction."""
        self._register({filename: settings for filename in filenames})

    def names(self) -> list[str]:
        return self.ioHub.names()

    def extract(self, name: str) -> Any:
        return self._link(name).read()

    def post(self, obj: Any, name: str) -> None:
        if name not in self:
            raise ValueError(f"{name=} write handler not specified in container={self.path}")
        self._link(name).write(obj, overwrite=self._OVERWRITE or None)
