"""Enum members with extra lookup names.

Equal values stay distinct members. A member is written as a value, or as a
value followed by an :class:`Alias`:

.. code-block:: python

    class Protocol(AliasEnum):
        HTTP = 80, Alias("http", "web")
        SSH = 22

``Protocol.get("web")`` is ``Protocol.HTTP``. A bare ``Alias`` (no value
beside it) stores ``None`` and still registers the names.
"""

from enum import Enum as StdEnum
from typing import Any

from pyswark.lib.enum import Mixin


class Alias:
    """The extra names for one enum member."""

    def __init__(self, alias: Any, *aliases: Any) -> None:
        if isinstance(alias, str) or not isinstance(alias, (set, list, tuple)):
            items = [alias]
        else:
            items = list(alias)
        self._values = frozenset((*items, *aliases))

    @property
    def valueset(self) -> frozenset[Any]:
        return self._values

    def __repr__(self) -> str:
        return f"Alias({set(self._values)!r})"


class AliasEnum(Mixin, StdEnum):
    """Members keep their own identity when their values compare equal.

    The stdlib stores a unique token on ``_value_`` so those members are not
    collapsed. ``member.value`` is the value written in the class body.
    ``get`` finds a member by its name, an alias, or the member itself.
    ``tryGet`` returns a default when nothing matches.
    """

    def __new__(cls, *values: Any) -> "AliasEnum":
        obj = object.__new__(cls)
        obj._value_ = object()
        return obj

    def __init__(self, *values: Any) -> None:
        if values and isinstance(values[-1], Alias):
            payload, alias = values[:-1], values[-1]
        else:
            payload, alias = values, Alias(())
        if len(payload) == 1:
            logical: Any = payload[0]
        elif payload:
            logical = tuple(payload)
        else:
            logical = None
        self._payload = logical
        names = frozenset((self.name, *alias.valueset))
        self._aliases = names
        self._register(names)

    @property
    def value(self) -> Any:
        return self._payload

    @property
    def aliases(self) -> frozenset[Any]:
        return self._aliases

    def __repr__(self) -> str:
        shown = sorted(self.aliases, key=str)
        return f"name={self.name}, value={self.value!r}, aliases={shown!r}"

    @classmethod
    def get(cls, alias_or_member: Any) -> "AliasEnum":
        """Return the member for a name, an alias, or the member itself."""
        if isinstance(alias_or_member, cls):
            return alias_or_member
        try:
            return cls[alias_or_member]
        except KeyError:
            pass
        member = cls.__dict__.get("_alias_index", {}).get(alias_or_member)
        if member is None:
            raise AliasEnumError(f"member not found for {alias_or_member!r}")
        return member

    @classmethod
    def tryGet(cls, alias_or_member: Any, default: Any = None) -> Any:
        """``get``, or ``default`` when the name is unknown."""
        try:
            return cls.get(alias_or_member)
        except AliasEnumError:
            return default

    @classmethod
    def toMapping(cls, attr: str = "value") -> dict[Any, Any]:
        """Every name and alias, pointing at ``attr`` on its member."""
        mapping: dict[Any, Any] = {}
        for member in cls:
            mapped = getattr(member, attr)
            for key in member.aliases:
                mapping[key] = mapped
        return mapping

    @classmethod
    def _missing_(cls, value: Any) -> "AliasEnum | None":
        matches = [member for member in cls if member.value == value]
        if len(matches) == 1:
            return matches[0]
        return None

    def _register(self, names: frozenset[Any]) -> None:
        cls = type(self)
        index: dict[Any, AliasEnum] = dict(cls.__dict__.get("_alias_index", {}))
        dupes = {name: index[name].name for name in names if name in index}
        if dupes:
            raise AliasEnumError(f"duplicate alias for {dupes}")
        for name in names:
            index[name] = self
        cls._alias_index = index


class AliasEnumError(Exception):
    """No member has the requested name, or two members claim the same one."""
