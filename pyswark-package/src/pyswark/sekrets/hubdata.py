from pyswark.sekrets import hub
from pyswark.sekrets.settings import Settings


DBs = [ Settings.GITHUB_IO_DEMO,
    Settings.GDRIVE2,
 ]


def build() -> hub.Hub:
    """Build the hub of configured secret catalogs."""
    built = hub.Hub()
    for setting in DBs:
        built.post(setting.uri, name=setting.name)
    return built


def __getattr__(name):
    if name == "HUB":
        from pyswark.sekrets import api

        return api.getHub()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
