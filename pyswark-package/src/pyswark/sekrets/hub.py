from pyswark.gluedb import hub
from pyswark.sekrets.settings import Settings


class Hub(hub.Hub):
    """A hub that accepts any ``Settings`` alias, such as ``'gdrive2'``, as a name."""

    def resolve_name(self, name: str) -> str:
        setting = Settings.tryGet(name)
        return setting.name if setting is not None else name
