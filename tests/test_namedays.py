from datetime import date, timedelta

from app.namedays import NAMEDAYS, nameday_line, nameday_parts


def test_every_day_of_a_leap_year_has_an_entry():
    day = date(2028, 1, 1)
    while day.year == 2028:
        assert NAMEDAYS[day.strftime("%m-%d")], day
        day += timedelta(days=1)


def test_single_name():
    assert nameday_line(date(2026, 11, 27)) == "Svátek má Xenie"
    assert nameday_line(date(2026, 12, 31)) == "Svátek má Silvestr"


def test_two_names():
    assert nameday_line(date(2026, 6, 29)) == "Svátek mají Petr a Pavel"
    assert nameday_line(date(2026, 12, 24)) == "Svátek mají Adam a Eva"


def test_days_without_a_name():
    assert nameday_line(date(2026, 1, 1)) == "Nový rok"
    assert nameday_line(date(2026, 5, 1)) == "Svátek práce"
    assert nameday_line(date(2026, 11, 2)) == "Památka zesnulých"
    assert nameday_line(date(2026, 12, 25)) == "Boží hod vánoční"


def test_leap_day():
    assert nameday_line(date(2028, 2, 29)) == "Svátek má Horymír"


def test_nameday_parts():
    assert nameday_parts(date(2026, 11, 27)) == ("Svátek má", "Xenie")
    assert nameday_parts(date(2026, 6, 29)) == ("Svátek mají", "Petr a Pavel")
    assert nameday_parts(date(2026, 1, 1)) == ("", "Nový rok")
