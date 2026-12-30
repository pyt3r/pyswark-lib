from datetime import datetime, timezone

from pydantic import Field, field_validator

from pyswark.lib.pydantic import base

from pyswark.core.models.timezones import ABBREVIATIONS, get_timezone


def _now() -> datetime:
    return datetime.now( timezone.utc )


def to_utc( value, tzname=None ) -> datetime:
    """Return *value* as an aware UTC ``datetime``.

    Accepts a ``datetime``, a date string, or the ``{data, dtype, tzname}``
    shape that older catalogs saved. Values without a timezone are UTC.
    """
    if hasattr( value, 'tzname' ) and hasattr( value, 'data' ) and not isinstance( value, datetime ):
        value = { 'data': value.data, 'tzname': value.tzname }
    if isinstance( value, dict ):
        if 'data' not in value:
            raise ValueError( f"expected a 'data' key in timestamp {value!r}" )
        return to_utc( value[ 'data' ], value.get( 'tzname' ))

    if not isinstance( value, datetime ):
        value = _parse( str( value ))
    if value.tzinfo is None:
        value = value.replace( tzinfo=get_timezone( tzname ) if tzname else timezone.utc )
    return value.astimezone( timezone.utc )


def _parse( text: str ) -> datetime:
    try:
        return datetime.fromisoformat( text )
    except ValueError:
        pass
    from dateutil import parser

    try:
        return parser.parse( text, tzinfos=ABBREVIATIONS, default=datetime( 2000, 1, 1 ))
    except ( ValueError, OverflowError ) as exc:
        raise ValueError( f"invalid timestamp {text!r}" ) from exc


class Info( base.BaseModel ):
    """Record metadata. Timestamps are aware UTC ``datetime`` values."""
    name          : str
    date_created  : datetime = Field( default_factory=_now )
    date_modified : datetime = Field( default_factory=_now )

    def clone( self, **kwargs ):
        """ set multiple attributes and return a new Info object """
        dump = self.model_dump()
        for k, v in kwargs.items():
            if k in dump:
                dump[ k ] = v
        return Info( **dump )

    @field_validator( 'date_created', 'date_modified', mode='before' )
    def _date( cls, date ):
        return to_utc( date ) if date else _now()
