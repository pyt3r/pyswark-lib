"""Resolve timezone names to ``tzinfo`` objects."""

import re
from datetime import timedelta, timezone, tzinfo
from functools import cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Abbreviations name one fixed offset. Use an IANA name such as
# ``America/New_York`` to follow daylight saving time.
ABBREVIATIONS: dict[str, tzinfo] = {
    name: timezone(timedelta(hours=hours), name)
    for name, hours in {
        "UTC": 0, "GMT": 0,
        "EST": -5, "EDT": -4, "CST": -6, "CDT": -5,
        "MST": -7, "MDT": -6, "PST": -8, "PDT": -7,
        "CET": 1, "CEST": 2, "IST": 5.5, "JST": 9,
        "AEST": 10, "AEDT": 11, "NZST": 12, "NZDT": 13,
    }.items()
}

_OFFSET = re.compile(r"(?:UTC)?([+-])(\d{2}):?(\d{2})")


@cache
def get_timezone(name: str) -> tzinfo:
    """Return the ``tzinfo`` for an IANA name, an abbreviation, or an offset."""
    upper = name.upper()
    if upper in ABBREVIATIONS:
        return ABBREVIATIONS[upper]
    if match := _OFFSET.fullmatch(upper):
        sign, hours, minutes = match.groups()
        offset = timedelta(hours=int(hours), minutes=int(minutes))
        return timezone(-offset if sign == "-" else offset)
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError(f"unknown timezone {name!r}") from None
