from pyswark.core.models import collection
from pyswark.folio import folio as folio_module
from pyswark.folio import hub as hub_module


def build_db_1():
    db = folio_module.Folio()
    db.post(collection.Dict({"a": 1}), name="a")
    db.post(collection.Dict({"b": 2, "c": 3}), name="b")
    return db


def build_db_2():
    db = folio_module.Folio()
    db.post(collection.Dict({"d": 4, "e": 5, "f": 6}), name="c")
    db.post(collection.Dict({"g": 7, "h": 8, "i": 9}), name="d")
    return db


def build_hub():
    hub = hub_module.Hub()
    hub.post(build_db_1(), name="db_1")
    hub.post(build_db_2(), name="db_2")
    return hub
