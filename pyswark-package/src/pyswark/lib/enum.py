"""Enum helpers: a dict view, generated source, and enums built from a mapping."""

import enum
import re
import sys


class Mixin:
    """Shared helpers for :class:`Enum` and alias enums."""

    @classmethod
    def asDict(cls) -> dict[str, object]:
        """Member name to ``member.value``, in definition order."""
        return {name: member.value for name, member in cls.__members__.items()}

    @classmethod
    def asPythonCode(cls, name: str = "") -> str:
        """Source that rebuilds these members by subclassing an empty enum base.

        An enum that already has members cannot be extended, so the base is the
        nearest member-less enum class that can be imported.
        """
        exported = cls._exportClass()
        import_stmt = f"from {exported.__module__} import {exported.__name__}"
        subclass = name or f"My{cls.__name__}"
        lines = [f"    {member} = {value!r}" for member, value in cls.asDict().items()]
        body = "\n".join(lines) if lines else "    pass"
        return f"{import_stmt}\n\nclass {subclass}({exported.__name__}):\n{body}\n"

    @classmethod
    def _exportClass(cls) -> type:
        """Nearest enum base with no members that can be imported.

        An enum that already has members cannot be subclassed, so generated
        source subclasses the empty base the members were defined on.
        """
        for candidate in cls.__mro__:
            if not isinstance(candidate, enum.EnumMeta):
                continue
            if getattr(candidate, "_member_names_", None):
                continue
            module = sys.modules.get(candidate.__module__)
            if module is not None and getattr(module, candidate.__name__, None) is candidate:
                return candidate
        return cls

    @classmethod
    def createDynamically(cls, enum_members: dict[str, object], enum_name: str = ""):
        """Return a new enum class whose members are ``enum_members``.

        Keys that are not identifiers are rewritten. Two keys that rewrite to
        the same name raise ``ValueError`` instead of one silently replacing
        the other.
        """
        if not enum_name:
            enum_name = cls.__name__
        new_members: dict[str, object] = {}
        for key, value in enum_members.items():
            member_name = cls._toValidName(key)
            if member_name in new_members:
                raise ValueError(f"Member {member_name} already exists in enum {enum_name}")
            new_members[member_name] = value
        return cls(enum_name, new_members)

    @staticmethod
    def _toValidName(name: object) -> str:
        """Turn ``name`` into an identifier. A leading digit gains an underscore."""
        text = re.sub(r"\W", "_", str(name))
        if not text or text[0].isdigit():
            text = f"_{text}"
        while text.startswith("__"):
            text = text[1:]
        return text


class Enum(Mixin, enum.Enum):
    """stdlib ``Enum`` plus :class:`Mixin`."""
