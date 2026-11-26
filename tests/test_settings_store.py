import json
from datetime import time

from app.models import Direction, Settings, Stop
from app.settings_store import (load_settings, parse_settings_form, save_settings, stops_form_values,
                                stops_to_values)
from tests.factories import PRAHA, STOP_FORM, TREB, VALID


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


def test_roundtrip_with_stops(tmp_path):
    s = Settings(location=PRAHA, stops=(TREB,))
    save_settings(tmp_path / "s.json", s)
    assert load_settings(tmp_path / "s.json") == s


def test_old_settings_file_without_stops(tmp_path):
    path = tmp_path / "s.json"
    save_settings(path, Settings(location=PRAHA, prob_threshold=40))
    data = json.loads(path.read_text())
    data.pop("stops", None)
    path.write_text(json.dumps(data))
    assert load_settings(path) == Settings(location=PRAHA, prob_threshold=40)


def test_form_with_stops():
    s, errors = parse_settings_form({**VALID, **STOP_FORM})
    assert errors == {} and s.stops == (TREB,)


def test_form_stops_gaps_and_empty_rows():
    form = {**VALID, "stop-7-code": "Z2", "stop-7-dir-3-platforms": "3", "stop-7-dir-3-name": "B",
            "stop-2-code": "Z1", "stop-2-dir-9-platforms": "1, 4", "stop-2-dir-9-name": "A",
            "stop-2-dir-10-platforms": "", "stop-2-dir-10-name": "",
            "stop-5-code": "", "stop-5-dir-0-platforms": "", "stop-5-dir-0-name": ""}
    s, errors = parse_settings_form(form)
    assert errors == {}
    assert s.stops == (Stop("Z1", (Direction("A", ("1", "4")),)), Stop("Z2", (Direction("B", ("3",)),)))


def test_stop_validation_messages():
    _, e = parse_settings_form({**VALID, **STOP_FORM, "stop-0-code": "Z 50"})
    assert e["stop-0-code"] == "Zadej kód zastávky, třeba Z50146."
    _, e = parse_settings_form({**VALID, **STOP_FORM, "stop-0-dir-0-platforms": "1;2"})
    assert e["stop-0-dir-0-platforms"] == "Zadej čísla nástupišť oddělená čárkou."
    _, e = parse_settings_form({**VALID, **STOP_FORM, "stop-0-dir-1-name": " "})
    assert e["stop-0-dir-1-name"] == "Zadej název směru."
    _, e = parse_settings_form({**VALID, "stop-0-code": "Z50146"})
    assert e["stop-0-dirs"] == "Přidej aspoň jeden směr."


def test_stops_form_values_roundtrip():
    assert stops_to_values((TREB,))[0]["directions"][1] == {"key": "1", "platforms": "2", "name": "Centrum"}
    assert stops_form_values(STOP_FORM) == stops_to_values((TREB,))


def test_stop_code_and_platforms_are_uppercased():
    s, _ = parse_settings_form({**VALID, **STOP_FORM, "stop-0-code": " z50146 ", "stop-0-dir-0-platforms": "1a, 2"})
    assert s.stops[0].code == "Z50146" and s.stops[0].directions[0].platforms == ("1A", "2")


def test_broken_stops_keep_other_settings(tmp_path):
    path = tmp_path / "s.json"
    save_settings(path, Settings(location=PRAHA, prob_threshold=40, stops=(TREB,)))
    for broken in (None, "x", [{"code": "Z1"}], [{"code": "Z1", "directions": [{"name": "A"}]}]):
        data = json.loads(path.read_text())
        data["stops"] = broken
        path.write_text(json.dumps(data))
        assert load_settings(path) == Settings(location=PRAHA, prob_threshold=40)


def test_show_news_checkbox():
    assert parse_settings_form(VALID)[0].show_news is True
    form = {k: v for k, v in VALID.items() if k != "show_news"}
    assert parse_settings_form(form)[0].show_news is False


def test_show_news_roundtrip_and_old_file(tmp_path):
    path = tmp_path / "s.json"
    save_settings(path, Settings(location=PRAHA, show_news=False))
    assert load_settings(path).show_news is False
    data = json.loads(path.read_text())
    del data["show_news"]
    path.write_text(json.dumps(data))
    assert load_settings(path).show_news is True


def test_show_news_string_false_is_off(tmp_path):
    path = tmp_path / "s.json"
    save_settings(path, Settings(location=PRAHA))
    data = json.loads(path.read_text())
    data["show_news"] = "false"
    path.write_text(json.dumps(data))
    assert load_settings(path).show_news is False
