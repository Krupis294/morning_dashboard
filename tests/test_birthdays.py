import json
import logging
from datetime import date

from app.birthdays import load_birthdays, next_occurrence, save_birthdays, upcoming
from app.models import Birthday

PETR = Birthday("Petr", 29, 11, 1996)
JANA = Birthday("Jana", 2, 12, None)
LEAP = Birthday("Horymír", 29, 2, 2000)
TODAY = date(2026, 11, 28)


def test_today_counts():
    assert next_occurrence(Birthday("René", 28, 11, None), TODAY) == date(2026, 11, 28)


def test_later_this_year_or_next_year():
    assert next_occurrence(PETR, TODAY) == date(2026, 11, 29)
    assert next_occurrence(Birthday("Eva", 14, 3, 1985), TODAY) == date(2027, 3, 14)


def test_year_end_wrap():
    [u] = upcoming((Birthday("Nový", 1, 1, 1990),), date(2026, 12, 31))
    assert (u.on, u.days, u.age) == (date(2027, 1, 1), 1, 37)


def test_leap_day_birthday():
    assert next_occurrence(LEAP, date(2027, 2, 1)) == date(2027, 2, 28)
    assert next_occurrence(LEAP, date(2028, 2, 28)) == date(2028, 2, 29)
    assert next_occurrence(LEAP, date(2027, 3, 1)) == date(2028, 2, 29)


def test_age_zero_moves_a_year_on():
    assert next_occurrence(Birthday("Mia", 28, 11, 2026), TODAY) == date(2027, 11, 28)


def test_upcoming_sorted_with_age():
    items = upcoming((JANA, Birthday("Eva", 14, 3, 1985), PETR), TODAY)
    assert [(u.birthday.name, u.days, u.age) for u in items] == [("Petr", 1, 30), ("Jana", 4, None), ("Eva", 106, 42)]


def test_same_day_sorted_by_name():
    items = upcoming((Birthday("Petr", 2, 12, None), JANA), TODAY)
    assert [u.birthday.name for u in items] == ["Jana", "Petr"]


def test_save_and_load_roundtrip_sorted(tmp_path):
    path = tmp_path / "birthdays.json"
    save_birthdays(path, [JANA, PETR, LEAP])
    assert load_birthdays(path) == (LEAP, PETR, JANA)
    assert '"year": null' in path.read_text(encoding="utf-8")


def test_missing_file_is_empty(tmp_path, caplog):
    with caplog.at_level(logging.WARNING, logger="app.birthdays"):
        assert load_birthdays(tmp_path / "birthdays.json") == ()
    assert caplog.text == ""


def test_unreadable_file_is_empty_and_logged(tmp_path, caplog):
    path = tmp_path / "birthdays.json"
    path.write_text("{not json", encoding="utf-8")
    with caplog.at_level(logging.WARNING, logger="app.birthdays"):
        assert load_birthdays(path) == ()
    assert "birthdays.json" in caplog.text


def test_bad_entries_are_skipped(tmp_path):
    path = tmp_path / "birthdays.json"
    path.write_text(json.dumps([
        {"name": "Petr", "day": 29, "month": 11, "year": 1996},
        {"name": "", "day": 1, "month": 1, "year": None},
        {"name": "Duben", "day": 31, "month": 4, "year": None},
        {"name": "Přestupný", "day": 29, "month": 2, "year": 2001},
        {"name": "Text", "day": "5", "month": 5, "year": None},
        {"name": "Pravda", "day": 5, "month": 5, "year": True},
        "junk",
        {"name": "Ola", "day": 5, "month": 5},
    ]), encoding="utf-8")
    assert load_birthdays(path) == (PETR, Birthday("Ola", 5, 5, None))
