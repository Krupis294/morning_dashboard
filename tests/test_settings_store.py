from datetime import time

from app.models import Settings
from app.settings_store import load_settings, parse_settings_form, save_settings
from tests.factories import PRAHA, VALID


def test_roundtrip(tmp_path):
    s = Settings(location=PRAHA, watch_until=time(16, 30), prob_threshold=40, mm_threshold=0.5)
    save_settings(tmp_path / "s.json", s)
    assert load_settings(tmp_path / "s.json") == s


def test_missing_and_corrupted_file_give_defaults(tmp_path):
    assert load_settings(tmp_path / "none.json") == Settings()
    (tmp_path / "bad.json").write_text("{oops")
    assert load_settings(tmp_path / "bad.json") == Settings()


def test_valid_form():
    s, errors = parse_settings_form(VALID)
    assert errors == {} and s == Settings(location=PRAHA)


def test_mm_accepts_decimal_comma():
    s, _ = parse_settings_form({**VALID, "mm_threshold": "0,3"})
    assert s.mm_threshold == 0.3


def test_city_must_come_from_search():
    _, errors = parse_settings_form({**VALID, "city_latitude": ""})
    assert errors["city"] == "Vyber město ze seznamu."
    _, errors = parse_settings_form({**VALID, "city_timezone": "Mars/Base"})
    assert errors["city"] == "Vyber město ze seznamu."


def test_time_from_hour_and_minute():
    s, _ = parse_settings_form({**VALID, "watch_hour": "7", "watch_minute": "35"})
    assert s.watch_until == time(7, 35)


def test_invalid_time():
    for field, bad in (("watch_hour", "24"), ("watch_minute", "60"), ("watch_hour", "abc"), ("watch_minute", "")):
        _, errors = parse_settings_form({**VALID, field: bad})
        assert errors["watch_until"] == "Vyber platný čas."


def test_threshold_ranges():
    _, e = parse_settings_form({**VALID, "prob_threshold": "101"})
    assert e["prob_threshold"] == "Zadej číslo od 0 do 100."
    _, e = parse_settings_form({**VALID, "mm_threshold": "0"})
    assert e["mm_threshold"] == "Zadej číslo od 0,1 do 10."


def test_unknown_timezone_in_file_gives_defaults(tmp_path):
    path = tmp_path / "s.json"
    save_settings(path, Settings(location=PRAHA))
    path.write_text(path.read_text().replace("Europe/Prague", "Mars/Base"))
    assert load_settings(path) == Settings()
