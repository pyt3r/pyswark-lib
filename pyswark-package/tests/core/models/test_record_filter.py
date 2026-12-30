import json
from datetime import UTC, datetime, timedelta

import pytest
from pyswark.core.models.body import Body
from pyswark.core.models.db import Db
from pyswark.core.models.info import Info
from pyswark.core.models.record import Record
from pyswark.core.models.record_filter import CatalogRecordFilter, FilterEntrySpec

REGISTRY_MODEL = "pyswark.core.models.record.Record"
OTHER_MODEL = "pyswark.lib.pydantic.base.BaseModel"


def _body(*, kind=None, app="baseball", extra=None, model=REGISTRY_MODEL):
    payload = {"executableId": "x", "app": app, "status": "registered"}
    if kind is not None:
        payload["kind"] = kind
    if extra:
        payload.update(extra)
    return Body(model=model, contents=json.dumps(payload))


def _post(
    catalog,
    name,
    *,
    kind=None,
    created=None,
    app="baseball",
    extra=None,
    model=REGISTRY_MODEL,
):
    info_kw = {"name": name}
    if created is not None:
        info_kw["date_created"] = created
    catalog.post(
        Record(info=Info(**info_kw), body=_body(kind=kind, app=app, extra=extra, model=model)),
        name=name,
    )


def _names(catalog, filters=None, **kwargs):
    kwargs.setdefault("sort_key", "name")
    rows, total = catalog.listRecords(filters=filters, **kwargs)
    return [row.info.name for row in rows], total


def _ids(catalog):
    rows, _total = catalog.listRecords(sort_key="id")
    return {row.info.name: row.id for row in rows}


@pytest.fixture
def catalog(tmp_path):
    db = Db.openCatalog(tmp_path / "registry.db")
    now = datetime.now(UTC).replace(tzinfo=None)
    _post(db, "basic-old", kind="basic", created=now - timedelta(days=30))
    _post(db, "basic-new", kind=None, created=now - timedelta(days=2))
    _post(db, "playbook-one", kind="playbook", created=now - timedelta(days=1))
    _post(
        db,
        "context-one",
        kind="context",
        created=now - timedelta(days=1),
        extra={"note": "alpha_beta"},
    )
    _post(db, "Playbook-Two", kind="playbook", created=now - timedelta(days=3), app="football")
    _post(db, "other-model", kind="basic", created=now - timedelta(days=1), model=OTHER_MODEL)
    yield db
    db.dispose()


@pytest.mark.parametrize(
    "raw",
    [None, {}, {"global": "  "}, {"columns": {"name": "  "}}],
)
def test_from_request_returns_none_when_empty(raw):
    assert CatalogRecordFilter.from_request(raw) is None


def test_from_request_parses_columns_and_exact_flags():
    spec = CatalogRecordFilter.from_request(
        {
            "global": "needle",
            "mode": "any",
            "columns": {"kind": "playbook", "dateCreated": "7d"},
            "nameExact": True,
            "bodyModelExact": True,
        }
    )

    assert spec is not None
    assert spec.global_ == "needle"
    assert spec.mode == "any"
    assert spec.columns["kind"] == "playbook"
    assert spec.columns["dateCreated"] == "7d"
    assert spec.exact_columns == frozenset({"name", "bodyModel"})


def test_from_request_copies_legacy_keys_and_keeps_explicit_columns():
    spec = CatalogRecordFilter.from_request(
        {"name": " play ", "id": "3", "kind": "basic", "columns": {"name": "keep"}}
    )

    assert spec is not None
    assert spec.columns == {"name": "keep", "id": "3", "kind": "basic"}


def test_from_request_defaults_an_unknown_mode_to_all():
    spec = CatalogRecordFilter.from_request({"global": "x", "mode": "nope"})

    assert spec is not None
    assert spec.mode == "all"


def test_from_request_keeps_valid_entries_and_drops_the_rest():
    spec = CatalogRecordFilter.from_request(
        {
            "entries": [
                {"field": "name", "operator": "contains", "value1": " play "},
                {"field": "", "operator": "contains", "value1": "x"},
                {"field": "name", "operator": "nope", "value1": "x"},
                "bad",
                {"field": "id", "operator": "between", "value1": "1", "value2": "3"},
                {"field": "id", "operator": "between", "value1": "1"},
            ]
        }
    )

    assert spec is not None
    parsed = [(entry.field, entry.operator, entry.value1, entry.value2) for entry in spec.entries]
    assert parsed == [
        ("name", "contains", "play", None),
        ("id", "between", "1", "3"),
    ]


@pytest.mark.parametrize(
    "raw",
    [
        "bad",
        {"field": "", "operator": "contains", "value1": "x"},
        {"field": "name", "operator": "nope", "value1": "x"},
        {"field": "name", "operator": "contains", "value1": 1},
        {"field": "name", "operator": "contains", "value1": "  "},
        {"field": "id", "operator": "between", "value1": "1"},
    ],
)
def test_from_raw_rejects_an_incomplete_entry(raw):
    assert FilterEntrySpec.from_raw(raw) is None


def test_from_raw_strips_entry_values():
    entry = FilterEntrySpec.from_raw(
        {"field": "name", "operator": "contains", "value1": " x ", "value2": " y "}
    )

    assert entry is not None
    assert entry.value1 == "x"
    assert entry.value2 == "y"


def test_blank_global_filter_is_empty():
    assert CatalogRecordFilter().is_empty()
    assert CatalogRecordFilter(global_=" ").is_empty()
    assert not CatalogRecordFilter(columns={"name": "a"}).is_empty()


def test_no_filters_returns_every_record(catalog):
    names, total = _names(catalog)

    assert total == 6
    assert names == [
        "Playbook-Two",
        "basic-new",
        "basic-old",
        "context-one",
        "other-model",
        "playbook-one",
    ]


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        (CatalogRecordFilter(columns={"kind": "playbook"}), ["Playbook-Two", "playbook-one"]),
        (
            CatalogRecordFilter(columns={"kind": "basic"}),
            ["basic-new", "basic-old", "other-model"],
        ),
        (
            CatalogRecordFilter(columns={"kind": "playbook, context"}),
            ["Playbook-Two", "context-one", "playbook-one"],
        ),
        (CatalogRecordFilter(columns={"name": "playbook"}), ["Playbook-Two", "playbook-one"]),
        (CatalogRecordFilter(columns={"name": "PLAY"}), ["Playbook-Two", "playbook-one"]),
        (CatalogRecordFilter(columns={"name": "basic_"}), []),
        (CatalogRecordFilter(columns={"name": "%"}), []),
        (
            CatalogRecordFilter(columns={"dateCreated": "7d"}),
            ["Playbook-Two", "basic-new", "context-one", "other-model", "playbook-one"],
        ),
        (
            CatalogRecordFilter(columns={"dateCreated": "not-a-date"}),
            [
                "Playbook-Two",
                "basic-new",
                "basic-old",
                "context-one",
                "other-model",
                "playbook-one",
            ],
        ),
        (CatalogRecordFilter(columns={"app": "football"}), ["Playbook-Two"]),
        (CatalogRecordFilter(columns={"note": "alpha_beta"}), ["context-one"]),
        (CatalogRecordFilter(columns={"note": "%"}), []),
        (CatalogRecordFilter(columns={"bodyModel": "BaseModel"}), ["other-model"]),
        (CatalogRecordFilter(columns={"id": "nope"}), []),
        (CatalogRecordFilter(global_="context"), ["context-one"]),
        (CatalogRecordFilter(global_="football"), ["Playbook-Two"]),
        (
            CatalogRecordFilter(mode="any", columns={"name": "basic-old", "kind": "context"}),
            ["basic-old", "context-one"],
        ),
    ],
    ids=[
        "kind-playbook",
        "kind-basic-includes-missing",
        "kind-comma-list",
        "name-contains",
        "name-contains-ignores-case",
        "name-underscore-is-literal",
        "name-percent-is-literal",
        "date-created-since-7d",
        "date-created-invalid-is-ignored",
        "body-field-app",
        "body-field-note",
        "body-field-percent-is-literal",
        "body-model-contains",
        "id-non-numeric-matches-nothing",
        "global-kind-text",
        "global-body-text",
        "mode-any",
    ],
)
def test_column_filters_return_matching_records(catalog, filters, expected):
    names, total = _names(catalog, filters)

    assert names == expected
    assert total == len(expected)


def test_id_column_returns_the_named_record(catalog):
    record_id = _ids(catalog)["playbook-one"]

    names, total = _names(catalog, CatalogRecordFilter(columns={"id": str(record_id)}))

    assert names == ["playbook-one"]
    assert total == 1


def test_exact_name_requires_the_full_name(catalog):
    exact = CatalogRecordFilter(
        columns={"name": "Playbook-Two"},
        exact_columns=frozenset({"name"}),
    )
    partial = CatalogRecordFilter(columns={"name": "play"}, exact_columns=frozenset({"name"}))

    assert _names(catalog, exact)[0] == ["Playbook-Two"]
    assert _names(catalog, partial)[0] == []


def test_exact_body_model_requires_the_full_uri(catalog):
    exact = CatalogRecordFilter(
        columns={"bodyModel": OTHER_MODEL},
        exact_columns=frozenset({"bodyModel"}),
    )
    partial = CatalogRecordFilter(
        columns={"bodyModel": "BaseModel"},
        exact_columns=frozenset({"bodyModel"}),
    )

    assert _names(catalog, exact)[0] == ["other-model"]
    assert _names(catalog, partial)[0] == []


def test_iso_date_created_keeps_records_on_or_after_the_cutoff(catalog):
    cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=2, hours=1)

    names, total = _names(catalog, CatalogRecordFilter(columns={"dateCreated": cutoff.isoformat()}))

    assert names == ["basic-new", "context-one", "other-model", "playbook-one"]
    assert total == 4


def test_zulu_date_created_is_read_as_utc(catalog):
    cutoff = datetime.now(UTC) - timedelta(days=2, hours=1)
    token = cutoff.isoformat().replace("+00:00", "Z")

    names, total = _names(catalog, CatalogRecordFilter(columns={"dateCreated": token}))

    assert names == ["basic-new", "context-one", "other-model", "playbook-one"]
    assert total == 4


def test_pagination_reports_the_filtered_total(catalog):
    rows, total = catalog.listRecords(
        filters=CatalogRecordFilter(columns={"kind": "basic"}),
        sort_key="name",
        offset=0,
        limit=1,
    )

    assert total == 3
    assert len(rows) == 1
    assert rows[0].info.name == "basic-new"


@pytest.mark.parametrize(
    ("entry", "expected"),
    [
        (
            FilterEntrySpec(field="name", operator="contains", value1="play"),
            ["Playbook-Two", "playbook-one"],
        ),
        (
            FilterEntrySpec(field="name", operator="equals", value1="playbook-one"),
            ["playbook-one"],
        ),
        (
            FilterEntrySpec(field="kind", operator="oneOf", value1="playbook, context"),
            ["Playbook-Two", "context-one", "playbook-one"],
        ),
        (
            FilterEntrySpec(field="kind", operator="equals", value1="basic"),
            ["basic-new", "basic-old", "other-model"],
        ),
        (
            FilterEntrySpec(field="kind", operator="contains", value1="play"),
            ["Playbook-Two", "playbook-one"],
        ),
        (
            FilterEntrySpec(field="dateCreated", operator="gte", value1="7d"),
            ["Playbook-Two", "basic-new", "context-one", "other-model", "playbook-one"],
        ),
        (
            FilterEntrySpec(field="dateCreated", operator="lt", value1="7d"),
            ["basic-old"],
        ),
        (
            FilterEntrySpec(field="dateCreated", operator="equals", value1="7d"),
            ["Playbook-Two", "basic-new", "context-one", "other-model", "playbook-one"],
        ),
        (
            FilterEntrySpec(field="dateCreated", operator="gte", value1="not-a-date"),
            [
                "Playbook-Two",
                "basic-new",
                "basic-old",
                "context-one",
                "other-model",
                "playbook-one",
            ],
        ),
        (
            FilterEntrySpec(field="dateCreated", operator="lt", value1="not-a-date"),
            [
                "Playbook-Two",
                "basic-new",
                "basic-old",
                "context-one",
                "other-model",
                "playbook-one",
            ],
        ),
        (
            FilterEntrySpec(field="dateCreated", operator="equals", value1="not-a-date"),
            [
                "Playbook-Two",
                "basic-new",
                "basic-old",
                "context-one",
                "other-model",
                "playbook-one",
            ],
        ),
        (
            FilterEntrySpec(
                field="dateCreated",
                operator="between",
                value1="7d",
                value2="not-a-date",
            ),
            [
                "Playbook-Two",
                "basic-new",
                "basic-old",
                "context-one",
                "other-model",
                "playbook-one",
            ],
        ),
        (
            FilterEntrySpec(field="app", operator="contains", value1="football"),
            ["Playbook-Two"],
        ),
        (
            FilterEntrySpec(field="app", operator="equals", value1="football"),
            [
                "Playbook-Two",
                "basic-new",
                "basic-old",
                "context-one",
                "other-model",
                "playbook-one",
            ],
        ),
        (
            FilterEntrySpec(field="bodyModel", operator="equals", value1=OTHER_MODEL),
            ["other-model"],
        ),
    ],
    ids=[
        "name-contains",
        "name-equals",
        "kind-one-of",
        "kind-equals-includes-missing",
        "kind-contains",
        "date-gte-7d",
        "date-lt-7d",
        "date-equals-7d-means-since",
        "date-invalid-is-ignored",
        "date-lt-invalid-is-ignored",
        "date-equals-invalid-is-ignored",
        "date-between-invalid-is-ignored",
        "body-field-contains",
        "body-field-equals-is-ignored",
        "body-model-equals",
    ],
)
def test_entry_filters_return_matching_records(catalog, entry, expected):
    names, total = _names(catalog, CatalogRecordFilter(entries=[entry]))

    assert names == expected
    assert total == len(expected)


@pytest.mark.parametrize(
    ("operator", "value1", "value2", "expected"),
    [
        ("equals", "playbook-one", None, ["playbook-one"]),
        ("contains", "playbook-one", None, ["playbook-one"]),
        ("gt", "playbook-one", None, ["Playbook-Two", "context-one", "other-model"]),
        (
            "gte",
            "playbook-one",
            None,
            ["Playbook-Two", "context-one", "other-model", "playbook-one"],
        ),
        ("lt", "playbook-one", None, ["basic-new", "basic-old"]),
        ("lte", "playbook-one", None, ["basic-new", "basic-old", "playbook-one"]),
        ("oneOf", "basic-old, playbook-one", None, ["basic-old", "playbook-one"]),
        ("between", "basic-new", "context-one", ["basic-new", "context-one", "playbook-one"]),
        ("between", "context-one", "basic-new", ["basic-new", "context-one", "playbook-one"]),
        ("between", "basic-new", "nope", []),
        ("equals", "nope", None, []),
        ("oneOf", "1, nope", None, []),
    ],
)
def test_id_entry_filters_return_matching_records(catalog, operator, value1, value2, expected):
    ids = _ids(catalog)
    resolved_v1 = ",".join(
        str(ids[part.strip()]) if part.strip() in ids else part.strip()
        for part in value1.split(",")
    )
    resolved_v2 = str(ids[value2]) if value2 in ids else value2
    entry = FilterEntrySpec(field="id", operator=operator, value1=resolved_v1, value2=resolved_v2)

    names, total = _names(catalog, CatalogRecordFilter(entries=[entry]), sort_key="id")

    assert sorted(names) == sorted(expected)
    assert total == len(expected)


def test_date_between_keeps_records_inside_the_range(catalog):
    now = datetime.now(UTC).replace(tzinfo=None)
    entry = FilterEntrySpec(
        field="dateCreated",
        operator="between",
        value1=(now - timedelta(days=3, hours=1)).isoformat(),
        value2=(now - timedelta(days=1, hours=12)).isoformat(),
    )

    names, total = _names(catalog, CatalogRecordFilter(entries=[entry]))

    assert names == ["Playbook-Two", "basic-new"]
    assert total == 2


def test_entry_match_any_mode_unions_the_rows(catalog):
    spec = CatalogRecordFilter(
        mode="any",
        entries=[
            FilterEntrySpec(field="name", operator="equals", value1="basic-old"),
            FilterEntrySpec(field="kind", operator="equals", value1="context"),
        ],
    )

    names, total = _names(catalog, spec)

    assert names == ["basic-old", "context-one"]
    assert total == 2
