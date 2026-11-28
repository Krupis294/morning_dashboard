import fcntl
import json
import logging
import re
from datetime import date

import pytest

from app.birthdays import (ERR_DATE, ERR_FUTURE, ERR_NAME, birthdays_form_values, birthdays_lock, birthdays_to_values, load_birthdays,
                           next_occurrence, parse_birthdays_form, save_birthdays, upcoming)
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
        {"name": "Placeholder", "day": 1, "month": 1, "year": 9999},  # would need a year 10000 to celebrate
        {"name": "Huge", "day": 10 ** 20, "month": 1, "year": None},
    ]), encoding="utf-8")
    assert load_birthdays(path) == (PETR, Birthday("Ola", 5, 5, None))


def test_deeply_nested_file_is_empty(tmp_path):
    path = tmp_path / "birthdays.json"
    path.write_text("[" * 100_000 + "]" * 100_000, encoding="utf-8")
    assert load_birthdays(path) == ()


def form(*rows: tuple[str, str, str, str]) -> dict[str, str]:
    data = {}
    for i, (name, day, month, year) in enumerate(rows):
        data.update({f"bday-{i}-name": name, f"bday-{i}-day": day, f"bday-{i}-month": month, f"bday-{i}-year": year})
    return data


def test_parse_valid_rows():
    assert parse_birthdays_form(form(("Petr", "29", "11", "1996"), (" Jana ", "2", "12", "")), TODAY) == ((PETR, JANA), {})


def test_blank_rows_ignored():
    assert parse_birthdays_form(form(("", "", "", ""), ("  ", "", "", " ")), TODAY) == ((), {})


def test_form_values_sorted_numerically():
    data = {"bday-10-name": "B", "bday-2-name": "A", "bday-2-day": "1"}
    rows = birthdays_form_values(data)
    assert [r["key"] for r in rows] == ["2", "10"]
    assert rows[0] == {"key": "2", "id": "", "name": "A", "day": "1", "month": "", "year": ""}


def test_to_values():
    items = [Birthday("Petr", 29, 11, 1996, "aaaaaaaa"), Birthday("Jana", 2, 12, None, "bbbbbbbb")]
    assert birthdays_to_values(items) == [
        {"key": "0", "id": "aaaaaaaa", "name": "Petr", "day": "29", "month": "11", "year": "1996"},
        {"key": "1", "id": "bbbbbbbb", "name": "Jana", "day": "2", "month": "12", "year": ""},
    ]


def test_born_today_is_valid():
    assert parse_birthdays_form(form(("Mia", "28", "11", "2026")), TODAY) == ((Birthday("Mia", 28, 11, 2026),), {})


BAD_YEAR = "Zadej rok od 1900 do 2026, nebo ho nech prázdný."


@pytest.mark.parametrize("row, field, message", [
    (("", "1", "1", ""), "name", ERR_NAME),
    (("x" * 61, "1", "1", ""), "name", ERR_NAME),
    (("Eva", "31", "4", ""), "date", ERR_DATE),
    (("Eva", "", "5", ""), "date", ERR_DATE),
    (("Eva", "1", "1", "1899"), "year", BAD_YEAR),
    (("Eva", "1", "1", "abc"), "year", BAD_YEAR),
    (("Eva", "1", "1", "2027"), "year", BAD_YEAR),
    (("Eva", "29", "2", "2001"), "date", "Takové datum v roce 2001 nebylo."),
    (("Eva", "29", "11", "2026"), "year", ERR_FUTURE),
])
def test_row_errors(row, field, message):
    assert parse_birthdays_form(form(row), TODAY) == (None, {f"bday-0-{field}": message})


HEX8 = re.compile(r"^[0-9a-f]{8}$")


def test_load_assigns_stable_ids(tmp_path):
    path = tmp_path / "birthdays.json"
    eva = {"name": "Eva", "day": 1, "month": 1, "year": None}
    path.write_text(json.dumps([eva, eva]), encoding="utf-8")
    first, second = load_birthdays(path), load_birthdays(path)
    assert [b.id for b in first] == [b.id for b in second]
    assert first[0].id != first[1].id and all(HEX8.match(b.id) for b in first)


def test_load_keeps_valid_ids_and_replaces_bad(tmp_path):
    path = tmp_path / "birthdays.json"
    entry = {"name": "Eva", "day": 1, "month": 1, "year": None}
    path.write_text(json.dumps([{**entry, "id": i} for i in ("aaaaaaaa", "aaaaaaaa", "XYZ", 5)]), encoding="utf-8")
    ids = [b.id for b in load_birthdays(path)]
    assert ids[0] == "aaaaaaaa"
    assert len(set(ids)) == 4 and all(HEX8.match(i) for i in ids)


def test_save_writes_ids_and_fills_missing(tmp_path):
    path = tmp_path / "birthdays.json"
    save_birthdays(path, [Birthday("Petr", 29, 11, 1996, "aaaaaaaa"), JANA])
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data[0]["id"] == "aaaaaaaa"
    assert HEX8.match(data[1]["id"]) and data[1]["id"] != "aaaaaaaa"
    assert [p.name for p in tmp_path.iterdir()] == ["birthdays.json"]


def test_roundtrip_keeps_ids(tmp_path):
    path = tmp_path / "birthdays.json"
    save_birthdays(path, [PETR, JANA])
    ids = [b.id for b in load_birthdays(path)]
    save_birthdays(path, load_birthdays(path))
    assert [b.id for b in load_birthdays(path)] == ids


def test_parse_keeps_row_ids():
    items, errors = parse_birthdays_form({"bday-0-id": "aaaaaaaa", **form(("Petr", "29", "11", "1996"))}, TODAY)
    assert errors == {} and items[0].id == "aaaaaaaa"


def test_blanked_row_with_id_is_deleted():
    assert parse_birthdays_form({"bday-0-id": "aaaaaaaa", **form(("", "", "", ""))}, TODAY) == ((), {})


def test_lock_excludes_others(tmp_path):
    path = tmp_path / "birthdays.json"
    with birthdays_lock(path):
        with open(tmp_path / "birthdays.json.lock", "a") as other:
            with pytest.raises(BlockingIOError):
                fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
    with open(tmp_path / "birthdays.json.lock", "a") as other:
        fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)  # free again
