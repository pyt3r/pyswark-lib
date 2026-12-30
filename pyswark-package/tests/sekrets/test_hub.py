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


def test_get_extract_acquire_from_db_resolve_alias():
    hub = _hub_with_gdrive2()
    canonical = Settings.GDRIVE2.name
    alias = "gdrive2"

    rec_direct = hub.getFromDb(canonical, "alice")
    rec_alias = hub.getFromDb(alias, "alice")

    assert rec_alias.info.name == rec_direct.info.name
    assert rec_alias.body.model == rec_direct.body.model
    assert rec_alias.body.contents == rec_direct.body.contents
    assert hub.extractFromDb(alias, "alice") == hub.extractFromDb(canonical, "alice")
    assert type(hub.acquireFromDb(alias, "alice")) is type(hub.acquireFromDb(canonical, "alice"))


def test_delete_from_db_resolves_alias_and_deletes():
    hub = _hub_with_gdrive2()

    deleted = hub.deleteFromDb("gdrive2", "alice", overwrite=False)

    assert deleted is True


def test_write_resolves_settings_alias(tmp_path):
    hub = sekrets_hub.Hub()
    db = sekrets_db.Db()
    db.post(generic_model.Sekret(sekret="s"), name="alice")
    hub.post(tmp_path / "gdrive2.pjson", name=Settings.GDRIVE2.name)

    hub.write(db, "gdrive2")

    assert hub.names() == [Settings.GDRIVE2.name]
    assert hub.extract("gdrive2").names() == ["alice"]


def test_post_put_and_merge_to_db_resolve_alias():
    hub = _hub_with_gdrive2()
    extra = sekrets_db.Db()
    extra.post(generic_model.Sekret(sekret="two"), name="bob")

    hub.postToDb(generic_model.Sekret(sekret="carol"), "gdrive2", name="carol")
    hub.putToDb(generic_model.Sekret(sekret="updated"), "gdrive2", name="alice")
    hub.mergeToDb(extra, "gdrive2")

    names = set(hub.extract("GDRIVE2").names())
    assert names == {"alice", "bob", "carol"}
    assert hub.extractFromDb("gdrive2", "alice")["sekret"] == "updated"
