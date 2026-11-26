from datetime import date, datetime, time

from app.czech import format_date_long, format_date_short, format_time


def test_long_date():
    assert format_date_long(date(2026, 11, 26)) == "čtvrtek 26. listopadu"
    assert format_date_long(date(2026, 3, 1)) == "neděle 1. března"


def test_short_date():
    assert format_date_short(date(2026, 11, 27)) == "pátek 27. 11."


def test_time_has_no_leading_zero_hour():
    assert format_time(time(9, 0)) == "9:00"
    assert format_time(time(17, 0)) == "17:00"
    assert format_time(datetime(2026, 11, 26, 5, 30)) == "5:30"
