"""
SQL-backed catalog record filters for GlueDb SQLite catalogs.

Used by the arena registry viewer's ``/__gluedb/records`` bridge so filtering
runs in SQLite instead of loading the full catalog into Python or the browser.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from sqlalchemy import ColumnElement, and_, func, or_
from sqlmodel import SQLModel

from pyswark.lib.pydantic import base


MatchMode = Literal[ "all", "any" ]

FilterOperator = Literal[
    "contains", "equals", "oneOf",
    "gt", "gte", "lt", "lte", "between",
]

_DATE_SINCE_RE = re.compile( r"^(\d+)d$", re.IGNORECASE )

_VALID_OPERATORS: frozenset[ str ] = frozenset({
    "contains", "equals", "oneOf",
    "gt", "gte", "lt", "lte", "between",
})


class FilterEntrySpec( base.BaseModel ):
    """One structured filter row mirrored from the UI QueryFilterPanel."""

    field    : str
    operator : FilterOperator
    value1   : str
    value2   : str | None = None

    @classmethod
    def from_raw( cls, raw: Any ) -> "FilterEntrySpec | None":
        if not isinstance( raw, dict ):
            return None
        field = raw.get( "field" )
        operator = raw.get( "operator" )
        value1 = raw.get( "value1" )
        value2 = raw.get( "value2" )
        if not isinstance( field, str ) or not field.strip():
            return None
        if operator not in _VALID_OPERATORS:
            return None
        if not isinstance( value1, str ):
            return None
        v1 = value1.strip()
        v2 = value2.strip() if isinstance( value2, str ) else None
        if operator == "between":
            if not v1 or not v2:
                return None
        else:
            if not v1:
                return None
        return cls( field=field, operator=operator, value1=v1, value2=v2 )


class CatalogRecordFilter( base.BaseModel ):
    """Filter spec mirrored from the arena UI FilterBar / records API."""

    global_        : str                       = ""
    mode           : MatchMode                  = "all"
    columns        : dict[ str, str ]           = {}
    entries        : list[ FilterEntrySpec ]    = []
    exact_columns  : frozenset[ str ]           = frozenset()

    model_config = { "populate_by_name": True }

    @classmethod
    def from_request( cls, raw: dict[ str, Any ] | None ) -> "CatalogRecordFilter | None":
        if not raw or not isinstance( raw, dict ):
            return None

        global_val = raw.get( "global" )
        if not isinstance( global_val, str ):
            global_val = ""

        mode = raw.get( "mode" )
        if mode not in ( "all", "any" ):
            mode = "all"

        columns: dict[ str, str ] = {}
        columns_raw = raw.get( "columns" )
        if isinstance( columns_raw, dict ):
            for key, val in columns_raw.items():
                if isinstance( key, str ) and isinstance( val, str ) and val.strip():
                    columns[ key ] = val.strip()

        for legacy_key in ( "name", "bodyModel", "id", "kind", "dateCreated" ):
            legacy_val = raw.get( legacy_key )
            if isinstance( legacy_val, str ) and legacy_val.strip():
                columns.setdefault( legacy_key, legacy_val.strip() )

        entries: list[ FilterEntrySpec ] = []
        entries_raw = raw.get( "entries" )
        if isinstance( entries_raw, list ):
            for raw_entry in entries_raw:
                parsed = FilterEntrySpec.from_raw( raw_entry )
                if parsed is not None:
                    entries.append( parsed )

        exact: set[ str ] = set()
        if raw.get( "nameExact" ) is True:
            exact.add( "name" )
        if raw.get( "bodyModelExact" ) is True:
            exact.add( "bodyModel" )

        if not global_val.strip() and not columns and not entries:
            return None

        return cls(
            global_       = global_val,
            mode          = mode,
            columns       = columns,
            entries       = entries,
            exact_columns = frozenset( exact ),
        )

    def is_empty( self ) -> bool:
        return not self.global_.strip() and not self.columns and not self.entries


def _like_pattern( needle: str ) -> str:
    escaped = (
        needle.replace( "\\", "\\\\" )
              .replace( "%",  "\\%" )
              .replace( "_",  "\\_" )
    )
    return f"%{escaped}%"


def _parse_date_created_since( raw: str ) -> datetime | None:
    token = raw.strip()
    if not token:
        return None
    match = _DATE_SINCE_RE.match( token )
    if match:
        days = int( match.group( 1 ))
        return datetime.now( timezone.utc ).replace( tzinfo=None ) - timedelta( days=days )
    try:
        parsed = datetime.fromisoformat( token.replace( "Z", "+00:00" ))
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone( timezone.utc ).replace( tzinfo=None )
        return parsed
    except ValueError:
        return None


def _kind_expr( body_table: type[ SQLModel ] ):
    raw_kind = func.json_extract( body_table.contents, "$.kind" )
    return func.coalesce( func.nullif( raw_kind, "" ), "basic" )


def _column_for_entry_field( field: str, *, record_table, info_table, body_table ):
    """Return ``(column_expr, kind)`` for a known catalog field, or ``(None, None)``.

    ``kind`` is ``"name" | "id" | "bodyModel" | "dateCreated" | "kind" | "json"``
    so callers know how to coerce values per operator.
    """
    if field == "name":
        return info_table.name, "name"
    if field == "id":
        return record_table.id, "id"
    if field == "bodyModel":
        return body_table.model, "bodyModel"
    if field == "dateCreated":
        return info_table.date_created, "dateCreated"
    if field == "kind":
        return _kind_expr( body_table ), "kind"
    return None, None


def _entry_clause(
    entry: FilterEntrySpec,
    *,
    record_table,
    info_table,
    body_table,
) -> ColumnElement[ bool ] | None:
    column, kind = _column_for_entry_field(
        entry.field,
        record_table = record_table,
        info_table   = info_table,
        body_table   = body_table,
    )
    if column is None:
        # Unknown column — fall back to LIKE on the JSON body for contains.
        if entry.operator == "contains":
            return body_table.contents.ilike( _like_pattern( entry.value1 ), escape="\\" )
        return None

    op = entry.operator
    v1 = entry.value1
    v2 = entry.value2 or ""

    if kind == "id":
        if op == "oneOf":
            try:
                values = [ int( p.strip() ) for p in v1.split( "," ) if p.strip() ]
            except ValueError:
                return record_table.id == -1
            return record_table.id.in_( values ) if values else None
        try:
            iv = int( v1 )
        except ValueError:
            return record_table.id == -1
        if op in ( "equals", "contains" ):
            return record_table.id == iv
        if op == "gt":
            return record_table.id > iv
        if op == "gte":
            return record_table.id >= iv
        if op == "lt":
            return record_table.id < iv
        if op == "lte":
            return record_table.id <= iv
        if op == "between":
            try:
                iv2 = int( v2 )
            except ValueError:
                return record_table.id == -1
            lo, hi = ( iv, iv2 ) if iv <= iv2 else ( iv2, iv )
            return and_( record_table.id >= lo, record_table.id <= hi )
        return None

    if kind == "dateCreated":
        lo = _parse_date_created_since( v1 )
        if op == "gte" or op == "gt":
            if lo is None:
                return None
            return info_table.date_created >= lo if op == "gte" else info_table.date_created > lo
        if op == "lte" or op == "lt":
            if lo is None:
                return None
            return info_table.date_created <= lo if op == "lte" else info_table.date_created < lo
        if op == "between":
            hi = _parse_date_created_since( v2 )
            if lo is None or hi is None:
                return None
            low, high = ( lo, hi ) if lo <= hi else ( hi, lo )
            return and_( info_table.date_created >= low, info_table.date_created <= high )
        # contains/equals on dateCreated: legacy date-since "7d" token
        if lo is not None:
            return info_table.date_created >= lo
        return None

    # String-like columns: name, bodyModel, kind
    if op == "contains":
        return column.ilike( _like_pattern( v1 ), escape="\\" )
    if op == "equals":
        return column == v1
    if op == "oneOf":
        parts = [ p.strip() for p in v1.split( "," ) if p.strip() ]
        return column.in_( parts ) if parts else None
    return None


def build_record_filter_clauses(
    filters     : CatalogRecordFilter,
    *,
    record_table,
    info_table,
    body_table,
) -> list[ ColumnElement[ bool ] ]:
    """Return SQLAlchemy WHERE fragments for *filters*."""
    clauses: list[ ColumnElement[ bool ] ] = []

    global_needle = filters.global_.strip()
    if global_needle:
        pattern = _like_pattern( global_needle )
        clauses.append(
            or_(
                info_table.name.ilike( pattern, escape="\\" ),
                body_table.model.ilike( pattern, escape="\\" ),
                body_table.contents.ilike( pattern, escape="\\" ),
            )
        )

    column_clauses: list[ ColumnElement[ bool ] ] = []
    for key, raw_val in filters.columns.items():
        val = raw_val.strip()
        if not val:
            continue

        if key == "name":
            if "name" in filters.exact_columns:
                column_clauses.append( info_table.name == val )
            else:
                column_clauses.append( info_table.name.ilike( _like_pattern( val ), escape="\\" ))
            continue

        if key == "id":
            try:
                column_clauses.append( record_table.id == int( val ))
            except ValueError:
                column_clauses.append( record_table.id == -1 )
            continue

        if key == "bodyModel":
            if "bodyModel" in filters.exact_columns:
                column_clauses.append( body_table.model == val )
            else:
                column_clauses.append( body_table.model.ilike( _like_pattern( val ), escape="\\" ))
            continue

        if key == "kind":
            kinds = [ k.strip() for k in val.split( "," ) if k.strip() ]
            if kinds:
                kind_col = _kind_expr( body_table )
                column_clauses.append( kind_col.in_( kinds ))
            continue

        if key == "dateCreated":
            cutoff = _parse_date_created_since( val )
            if cutoff is not None:
                column_clauses.append( info_table.date_created >= cutoff )
            continue

        column_clauses.append( body_table.contents.ilike( _like_pattern( val ), escape="\\" ))

    for entry in filters.entries:
        clause = _entry_clause(
            entry,
            record_table = record_table,
            info_table   = info_table,
            body_table   = body_table,
        )
        if clause is not None:
            column_clauses.append( clause )

    if column_clauses:
        if filters.mode == "any":
            clauses.append( or_( *column_clauses ))
        else:
            clauses.append( and_( *column_clauses ))

    return clauses
