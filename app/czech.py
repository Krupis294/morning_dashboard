"""Czech formatting of dates and times, independent of the system locale."""

from datetime import date, datetime, time

_WEEKDAYS = ("pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota", "neděle")
_MONTHS_GENITIVE = (
    "ledna", "února", "března", "dubna", "května", "června",
    "července", "srpna", "září", "října", "listopadu", "prosince",
)


def format_date_long(d: date) -> str:
    """E.g. 'čtvrtek 26. listopadu'."""
    return f"{_WEEKDAYS[d.weekday()]} {d.day}. {_MONTHS_GENITIVE[d.month - 1]}"


def format_date_short(d: date) -> str:
    """E.g. 'pátek 27. 11.'."""
    return f"{_WEEKDAYS[d.weekday()]} {d.day}. {d.month}."


def format_time(t: time | datetime) -> str:
    """E.g. '9:00', '17:00' (no leading zero on the hour)."""
    return f"{t.hour}:{t.minute:02d}"
