import pytest
from pyswark.sekrets import db as sekrets_db
from pyswark.sekrets import hub as sekrets_hub
from pyswark.sekrets.models import generic as generic_model
from pyswark.sekrets.settings import Settings


def _hub_with_gdrive2():
    db = sekrets_db.Db()
    db.post(
        generic_model.Sekret(sekret="top-secret", description="test"),
        name="alice",
    )
    hub = sekrets_hub.Hub()
    hub.post(db, name=Settings.GDRIVE2.name)
    return hub


@pytest.mark.parametrize("as_keyword", [False, True], ids=["positional", "keyword"])
def test_extract_resolves_settings_alias(as_keyword):
    hub = _hub_with_gdrive2()
    canonical = Settings.GDRIVE2.name
    alias = "gdrive2"

    extracted_alias = hub.extract(name=alias) if as_keyword else hub.extract(alias)
    extracted_canonical = hub.extract(canonical)

    assert extracted_alias.names() == extracted_canonical.names()
    assert extracted_alias.extract("alice") == extracted_canonical.extract("alice")


def test_lookups_and_edits_resolve_alias():
    hub = _hub_with_gdrive2()

    with hub.edit("gdrive2") as db:
        db.post({"sekret": "carol"}, name="carol")

    assert "gdrive2" in hub
    assert hub.get("gdrive2").info.name == Settings.GDRIVE2.name
    assert hub.extract("GDRIVE2").names() == ["alice", "carol"]


def test_write_resolves_settings_alias(tmp_path):
    hub = sekrets_hub.Hub()
    db = sekrets_db.Db()
    db.post(generic_model.Sekret(sekret="s"), name="alice")
    hub.post(tmp_path / "gdrive2.pjson", name=Settings.GDRIVE2.name)

    hub.write(db, "gdrive2")

    assert hub.names() == [Settings.GDRIVE2.name]
    assert hub.extract("gdrive2").names() == ["alice"]
