import pytest
from pydantic import ValidationError
from pyswark.core.models import primitive
from pyswark.core.models.db import Db
from pyswark.core.models.record_filter import RecordFilter


@pytest.fixture
def db():
    with Db() as catalog:
        catalog.post(primitive.Int(1), name="run-b", created="2024-01-01")
        catalog.post(primitive.String("x"), name="run-a", created="2024-02-01")
        catalog.post(primitive.Int(2), name="other", created="2024-03-01")
        yield catalog


def _names(page):
    return [r.info.name for r in page]


@pytest.mark.parametrize(
    ("where", "expected"),
    [
        ({}, ["run-b", "run-a", "other"]),
        ({"name": "other"}, ["other"]),
        ({"name_prefix": "run"}, ["run-b", "run-a"]),
        ({"name_contains": "the"}, ["other"]),
        ({"name_contains": "%"}, []),
        ({"group": "run"}, ["run-b", "run-a"]),
        ({"model": primitive.Int}, ["run-b", "other"]),
        ({"created_after": "2024-02-01"}, ["run-a", "other"]),
        ({"created_before": "2024-02-01"}, ["run-b"]),
        ({"modified_after": "2024-03-01"}, ["other"]),
        ({"modified_before": "2024-01-02"}, ["run-b"]),
        ({"group": "run", "model": primitive.Int}, ["run-b"]),
    ],
)
def test_query_filters_records(db, where, expected):
    page = db.query(where=RecordFilter(**where))

    assert _names(page) == expected
    assert page.total == len(expected)


def test_query_accepts_a_mapping(db):
    assert _names(db.query(where={"name": "other"})) == ["other"]


@pytest.mark.parametrize(
    ("order_by", "expected"),
    [
        ("name", ["other", "run-a", "run-b"]),
        ("-created", ["other", "run-a", "run-b"]),
        ("-id", ["other", "run-a", "run-b"]),
        ("model", ["run-b", "other", "run-a"]),
    ],
)
def test_query_orders_records(db, order_by, expected):
    assert _names(db.query(order_by=order_by)) == expected


def test_query_pages_and_reports_the_total(db):
    page = db.query(offset=1, limit=1)

    assert _names(page) == ["run-a"]
    assert page.total == 3
    assert _names(db.query(offset=2)) == ["other"]


@pytest.mark.parametrize(
    "where", [{"colour": "red"}, {"created_after": "soon"}, {"created_after": 5}, {"name": 3}]
)
def test_invalid_filters_are_rejected(db, where):
    with pytest.raises(ValidationError):
        db.query(where=where)


@pytest.mark.parametrize("options", [{"order_by": "colour"}, {"offset": -1}, {"limit": -1}])
def test_invalid_query_options_are_rejected(db, options):
    with pytest.raises(ValueError):
        db.query(**options)
