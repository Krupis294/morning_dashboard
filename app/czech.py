"""Czech formatting of dates and times, independent of the system locale."""

from datetime import date, datetime, time

_WEEKDAYS = ("pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota", "neděle")
_WEEKDAYS_SHORT = ("po", "út", "st", "čt", "pá", "so", "ne")
MONTHS_NOMINATIVE = (
    "leden", "únor", "březen", "duben", "květen", "červen",
    "červenec", "srpen", "září", "říjen", "listopad", "prosinec",
)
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


def format_date_compact(d: date) -> str:
    """E.g. 'ne 29. 11.'."""
    return f"{_WEEKDAYS_SHORT[d.weekday()]} {d.day}. {d.month}."


def in_days(n: int) -> str:
    """E.g. 'dnes', 'zítra', 'za 3 dny', 'za 5 dní'."""
    if n == 0:
        return "dnes"
    if n == 1:
        return "zítra"
    return f"za {n} {'dny' if 2 <= n <= 4 else 'dní'}"


def people_count(n: int) -> str:
    """E.g. 'zatím nikdo', '1 člověk', '3 lidé', '12 lidí'."""
    if n == 0:
        return "zatím nikdo"
    if n == 1:
        return "1 člověk"
    return f"{n} {'lidé' if 2 <= n <= 4 else 'lidí'}"
