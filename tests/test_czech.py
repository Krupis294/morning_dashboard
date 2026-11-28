from datetime import date, datetime, time

from app.czech import format_date_compact, format_date_long, format_date_short, format_time, in_days, people_count


def test_long_date():
    assert format_date_long(date(2026, 11, 26)) == "čtvrtek 26. listopadu"
    assert format_date_long(date(2026, 3, 1)) == "neděle 1. března"


def test_short_date():
    assert format_date_short(date(2026, 11, 27)) == "pátek 27. 11."


def test_time_has_no_leading_zero_hour():
    assert format_time(time(9, 0)) == "9:00"
    assert format_time(time(17, 0)) == "17:00"
    assert format_time(datetime(2026, 11, 26, 5, 30)) == "5:30"


def test_in_days():
    assert [in_days(n) for n in (0, 1, 2, 4, 5, 106)] == ["dnes", "zítra", "za 2 dny", "za 4 dny", "za 5 dní", "za 106 dní"]


def test_people_count():
    assert [people_count(n) for n in (0, 1, 2, 4, 5, 12)] == ["zatím nikdo", "1 člověk", "2 lidé", "4 lidé", "5 lidí", "12 lidí"]


def test_format_date_compact():
    assert format_date_compact(date(2026, 11, 29)) == "ne 29. 11."
