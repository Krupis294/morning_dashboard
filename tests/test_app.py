import html
import json
import logging
import re
import time as time_mod
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.birthdays import load_birthdays, save_birthdays
from app.dpo import StopBoard, Trip
from app.main import create_app
from app.models import Birthday, Settings
from app.openmeteo import OpenMeteoError
from app.settings_store import load_settings, save_settings
from tests.factories import (PRAHA, RAIN_CODES, RAIN_PRECIP, RAIN_PROBS, STOP_FORM, TREB, VALID, raw_forecast, rss,
                             rss_item)


def clock() -> datetime:
    return datetime(2026, 11, 26, 6, 45, tzinfo=ZoneInfo("Europe/Prague"))


class FakeClient:
    def __init__(self, fail: bool = False):
        self.fail = fail
        self.searches = 0

    def forecast(self, location):
        if self.fail:
            raise OpenMeteoError("down")
        return raw_forecast(probs=RAIN_PROBS, precip=RAIN_PRECIP, codes=RAIN_CODES)

    def search(self, query):
        self.searches += 1
        if self.fail:
            raise OpenMeteoError("down")
        return [PRAHA]


def _make(tmp_path, fail=False, with_city=False):
    if with_city:
        save_settings(tmp_path / "settings.json", Settings(location=PRAHA))
    return TestClient(create_app(tmp_path, FakeClient(fail), clock))


@pytest.fixture
def client(tmp_path):
    return _make(tmp_path)


@pytest.fixture
def client_with_praha(tmp_path):
    return _make(tmp_path, with_city=True)


@pytest.fixture
def client_with_praha_failing(tmp_path):
    return _make(tmp_path, fail=True, with_city=True)


def test_empty_state_without_city(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Nejdřív nastav město." in r.text and 'href="/nastaveni"' in r.text


def test_dashboard_shows_verdict(client_with_praha):
    r = client_with_praha.get("/")
    assert "Vezmi si deštník." in r.text and "Praha" in r.text and "čtvrtek 26. listopadu" in r.text
    assert "Od <b>14:00</b> prší" in r.text


def test_dashboard_survives_api_outage_without_cache(client_with_praha_failing):
    r = client_with_praha_failing.get("/")
    assert r.status_code == 200 and "Nemám předpověď." in r.text


def test_settings_form_prefilled(client_with_praha):
    r = client_with_praha.get("/nastaveni")
    assert 'value="Praha"' in r.text
    assert 'type="time"' not in r.text  # the native picker shows AM/PM on some devices
    assert '<option value="17" selected>17</option>' in r.text
    assert '<option value="0" selected>00</option>' in r.text
    assert '<option value="23">23</option>' in r.text


def test_settings_post_saves_and_redirects(client, tmp_path):
    r = client.post("/nastaveni", data={**VALID, "mm_threshold": "0,4"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"
    assert load_settings(tmp_path / "settings.json").mm_threshold == 0.4


def test_settings_post_shows_errors(client):
    r = client.post("/nastaveni", data={**VALID, "watch_hour": "99"})
    assert r.status_code == 400 and "Vyber platný čas." in r.text


def test_city_search(tmp_path):
    fake = FakeClient()
    c = TestClient(create_app(tmp_path, fake, clock))
    assert c.get("/api/mesta?q=P").json() == []
    assert fake.searches == 0
    assert c.get("/api/mesta?q=Prah").json()[0]["name"] == "Praha"


def test_city_search_outage(tmp_path, caplog):
    c = TestClient(create_app(tmp_path, FakeClient(fail=True), clock))
    with caplog.at_level(logging.WARNING, logger="app.main"):
        r = c.get("/api/mesta?q=Prah")
    assert r.status_code == 503 and r.json() == {"error": "Hledání teď nefunguje."}
    assert "down" in caplog.text


def test_no_dashes_in_pages(client_with_praha):
    for path in ("/", "/nastaveni", "/narozeniny"):
        text = client_with_praha.get(path).text
        assert "—" not in text and "–" not in text


def test_static_css_is_served(client):
    assert client.get("/static/css/app.css").status_code == 200


def test_unusual_saved_minute_stays_selectable(tmp_path):
    save_settings(tmp_path / "settings.json", Settings(location=PRAHA, watch_until=time(16, 7)))
    r = TestClient(create_app(tmp_path, FakeClient(), clock)).get("/nastaveni")
    assert '<option value="7" selected>07</option>' in r.text



class FakeDepartures:
    """Stands in for DepartureService; builds trips relative to the requested time."""

    def __init__(self, fail: bool = False, empty: bool = False):
        self.fail, self.empty = fail, empty
        self.names: dict[str, str] = {}

    def known_name(self, code):
        return self.names.get(code)

    def boards(self, codes, now):
        if self.fail:
            return {code: None for code in codes}
        self.names.update(dict.fromkeys(codes, "Třebovická"))
        trips = () if self.empty else (
            Trip("8", "Poruba,vozovna", "1", now + timedelta(seconds=300), now + timedelta(seconds=300)),
            Trip("4", "Hranečník", "2", now + timedelta(seconds=420), now + timedelta(seconds=540)),
        )
        return {code: StopBoard("Třebovická", trips) for code in codes}


def _make_with_stops(tmp_path, departures, weather_fail=False):
    save_settings(tmp_path / "settings.json", Settings(location=PRAHA, stops=(TREB,)))
    return TestClient(create_app(tmp_path, FakeClient(weather_fail), clock, departures))


def test_dashboard_shows_departures(tmp_path):
    text = _make_with_stops(tmp_path, FakeDepartures()).get("/").text
    assert 'id="departures"' in text and "Třebovická" in text and "Poruba, vozovna" in text
    assert "+2" in text and "5 min" in text


def test_departures_hidden_without_stops(client_with_praha):
    assert 'id="departures"' not in client_with_praha.get("/").text


def test_departures_fragment(tmp_path):
    r = _make_with_stops(tmp_path, FakeDepartures()).get("/odjezdy")
    assert r.status_code == 200 and 'id="departures"' in r.text and 'data-ts="' in r.text
    assert "aktualizováno 6:45" in r.text and "<html" not in r.text


def test_departures_fragment_without_stops(client_with_praha):
    r = client_with_praha.get("/odjezdy")
    assert r.status_code == 200 and r.text == ""


def test_departures_failed_stop(tmp_path):
    text = _make_with_stops(tmp_path, FakeDepartures(fail=True)).get("/").text
    assert "Odjezdy teď nejdou načíst." in text and "Vezmi si deštník." in text


def test_departures_shown_when_weather_down(tmp_path):
    text = _make_with_stops(tmp_path, FakeDepartures(), weather_fail=True).get("/").text
    assert "Nemám předpověď." in text and "Třebovická" in text


def test_empty_direction(tmp_path):
    text = _make_with_stops(tmp_path, FakeDepartures(empty=True)).get("/").text
    assert "Teď nic nejede." in text and "tram--idle" in text


def test_settings_shows_stop_cards(tmp_path):
    text = _make_with_stops(tmp_path, FakeDepartures()).get("/nastaveni").text
    assert 'name="stop-0-code" value="Z50146"' in text and 'value="Centrum"' in text
    assert 'name="stop-0-dir-1-name"' in text and "<template" in text


def test_settings_stop_card_shows_known_name(tmp_path):
    c = _make_with_stops(tmp_path, FakeDepartures())
    c.get("/")  # departures fetched once, so the stop name is known
    assert "Třebovická" in c.get("/nastaveni").text


def test_settings_post_saves_stops(client, tmp_path):
    r = client.post("/nastaveni", data={**VALID, **STOP_FORM}, follow_redirects=False)
    assert r.status_code == 303 and load_settings(tmp_path / "settings.json").stops == (TREB,)


def test_settings_stop_error_keeps_input(client):
    r = client.post("/nastaveni", data={**VALID, **STOP_FORM, "stop-0-code": "Z 1"})
    assert r.status_code == 400 and "Zadej kód zastávky, třeba Z50146." in r.text and 'value="Z 1"' in r.text


def test_weather_and_departures_are_fetched_at_the_same_time(tmp_path):
    class SlowClient(FakeClient):
        def forecast(self, location):
            time_mod.sleep(0.6)
            return super().forecast(location)

    class SlowDepartures(FakeDepartures):
        def boards(self, codes, now):
            time_mod.sleep(0.6)
            return super().boards(codes, now)

    save_settings(tmp_path / "settings.json", Settings(location=PRAHA, stops=(TREB,)))
    c = TestClient(create_app(tmp_path, SlowClient(), clock, SlowDepartures()))
    start = time_mod.monotonic()
    text = c.get("/").text
    assert time_mod.monotonic() - start < 1.0
    assert "Vezmi si deštník." in text and "Třebovická" in text


def test_tram_starts_at_far_end_until_script_moves_it(tmp_path):
    text = _make_with_stops(tmp_path, FakeDepartures()).get("/odjezdy").text
    assert 'style="--pos: 0"' in text and "--pos: 0." not in text


def test_page_titles_say_dashboard(client_with_praha):
    assert "<title>Dashboard</title>" in client_with_praha.get("/").text
    assert "<title>Nastavení · Dashboard</title>" in client_with_praha.get("/nastaveni").text


def test_favicons_are_served(client):
    page = client.get("/").text
    assert 'rel="icon" href="/static/favicon.svg"' in page and 'rel="apple-touch-icon"' in page
    for path in ("/static/favicon.svg", "/static/favicon-32.png", "/static/apple-touch-icon.png", "/favicon.ico"):
        assert client.get(path).status_code == 200, path



def _make_with_news(tmp_path, show_news=True, fetch=None):
    calls = []

    def news_fetch():
        calls.append(1)
        if fetch:
            return fetch()
        return rss([rss_item(pub="Thu, 26 Nov 2026 05:00:00 +0000")])

    save_settings(tmp_path / "settings.json", Settings(location=PRAHA, show_news=show_news))
    return TestClient(create_app(tmp_path, FakeClient(), clock, None, news_fetch)), calls


def test_dashboard_shows_news(tmp_path):
    c, _ = _make_with_news(tmp_path)
    text = c.get("/").text
    assert 'id="news"' in text and "Novinky" in text and "North Korea-Linked PolinRider" in text
    assert 'href="https://thehackernews.com/2026/11/north-korea-linked-polinrider-poisons.html"' in text
    assert 'target="_blank" rel="noopener noreferrer"' in text
    assert '/w240-h136-c/gitcat.jpg"' in text and 'loading="lazy"' in text and "před 45 min" in text


def test_news_hidden_when_switched_off(tmp_path):
    c, calls = _make_with_news(tmp_path, show_news=False)
    assert 'id="news"' not in c.get("/").text and calls == []


def test_news_hidden_when_feed_down_without_cache(tmp_path):
    from app.news import NewsError

    def down():
        raise NewsError("down")

    c, _ = _make_with_news(tmp_path, fetch=down)
    r = c.get("/")
    assert r.status_code == 200 and 'id="news"' not in r.text and "Vezmi si deštník." in r.text


def test_settings_has_news_checkbox(tmp_path):
    c, _ = _make_with_news(tmp_path)
    assert 'name="show_news"' in c.get("/nastaveni").text and "checked" in c.get("/nastaveni").text


def test_unexpected_news_error_does_not_break_page(tmp_path):
    def boom():
        raise RuntimeError("unexpected")

    c, _ = _make_with_news(tmp_path, fetch=boom)
    r = c.get("/")
    assert r.status_code == 200 and "Vezmi si deštník." in r.text and 'id="news"' not in r.text


def test_hanging_feed_does_not_hold_the_page(tmp_path, monkeypatch):
    import app.main
    monkeypatch.setattr(app.main, "NEWS_WAIT_S", 0.3)

    def hang():
        time_mod.sleep(2)
        return rss([rss_item()])

    c, _ = _make_with_news(tmp_path, fetch=hang)
    start = time_mod.monotonic()
    r = c.get("/")
    assert r.status_code == 200 and time_mod.monotonic() - start < 1.5


def test_nameday_on_dashboard(client_with_praha):
    text = client_with_praha.get("/").text
    assert 'class="chip"' in text and "ph-gift" in text
    assert '<span class="chip__label">Svátek má</span> <b class="chip__name">Artur</b>' in text


PETR = Birthday("Petr", 29, 11, 1996)
JANA = Birthday("Jana", 2, 12, None)
BDAY_FORM = {"bday-0-name": "Petr", "bday-0-day": "29", "bday-0-month": "11", "bday-0-year": "1996",
             "bday-1-name": "Jana", "bday-1-day": "2", "bday-1-month": "12", "bday-1-year": ""}


def test_birthdays_page_lists_saved(client, tmp_path):
    save_birthdays(tmp_path / "birthdays.json", [PETR])
    r = client.get("/narozeniny")
    assert r.status_code == 200
    assert 'value="Petr"' in r.text and 'value="1996"' in r.text
    assert '<option value="11" selected>listopad</option>' in r.text
    assert 'name="bday-1-name" value=""' in r.text  # an empty row to add someone without JavaScript
    assert 'href="/"' in r.text


def test_birthdays_page_without_city(client):
    assert client.get("/narozeniny").status_code == 200


def test_birthdays_post_saves_and_redirects(client, tmp_path):
    r = client.post("/narozeniny", data=BDAY_FORM, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"
    assert load_birthdays(tmp_path / "birthdays.json") == (PETR, JANA)


def test_birthdays_post_error_keeps_input_and_file(client, tmp_path):
    path = tmp_path / "birthdays.json"
    save_birthdays(path, [PETR])
    r = client.post("/narozeniny", data={"bday-0-name": "Eva", "bday-0-day": "31", "bday-0-month": "4", "bday-0-year": ""})
    assert r.status_code == 400
    assert "Vyber platný den a měsíc." in r.text and 'value="Eva"' in r.text
    assert load_birthdays(path) == (PETR,)


def test_dashboard_birthday_chip_and_dialog(tmp_path):
    save_birthdays(tmp_path / "birthdays.json", [PETR])
    text = _make(tmp_path, with_city=True).get("/").text
    assert 'data-dialog="birthdays-dialog"' in text and '<dialog id="birthdays-dialog"' in text
    assert "ph-cake" in text and "<b>Petr</b>" in text
    assert "Upravit seznam" not in text and 'href="/narozeniny"' not in text  # the list is edited from settings
    assert "/static/js/dialogs.js" in text


def test_dashboard_without_birthdays_offers_link(client_with_praha):
    text = client_with_praha.get("/").text
    assert "Přidat narozeniny" in text and 'href="/narozeniny"' in text
    assert 'id="birthdays-dialog"' not in text


def test_damaged_birthdays_file_keeps_page(tmp_path):
    (tmp_path / "birthdays.json").write_text("{broken", encoding="utf-8")
    r = _make(tmp_path, with_city=True).get("/")
    assert r.status_code == 200 and "Přidat narozeniny" in r.text


def test_nameday_dialog(client_with_praha):
    text = client_with_praha.get("/").text
    assert 'data-dialog="namedays-dialog"' in text and '<dialog id="namedays-dialog"' in text
    assert "Xenie" in text  # 27. 11.


def test_settings_links_birthdays(client):
    text = client.get("/nastaveni").text
    assert 'href="/narozeniny"' in text and "zatím nikdo" in text


def test_settings_shows_birthday_count(client, tmp_path):
    save_birthdays(tmp_path / "birthdays.json", [PETR, JANA])
    assert "2 lidé" in client.get("/nastaveni").text
    assert "2 lidé" in client.post("/nastaveni", data={**VALID, "watch_hour": "99"}).text


def test_birthdays_page_has_row_ids(client, tmp_path):
    save_birthdays(tmp_path / "birthdays.json", [Birthday("Petr", 29, 11, 1996, "aaaaaaaa")])
    assert 'name="bday-0-id" value="aaaaaaaa"' in client.get("/narozeniny").text


def base_of(text: str) -> str:
    return html.unescape(re.search(r'name="base" value="([^"]*)"', text)[1])


def bday_form(rows: list[tuple[str, str, str, str, str]], base: str | None) -> dict[str, str]:
    data = {} if base is None else {"base": base}
    for i, (id_, name, day, month, year) in enumerate(rows):
        data.update({f"bday-{i}-id": id_, f"bday-{i}-name": name, f"bday-{i}-day": day,
                     f"bday-{i}-month": month, f"bday-{i}-year": year})
    return data


def petr_row(base: str, **changes) -> tuple[str, str, str, str, str]:
    [petr] = json.loads(base)
    row = {"name": "Petr", "day": "29", "month": "11", "year": "1996", **changes}
    return (petr["id"], row["name"], row["day"], row["month"], row["year"])


def test_concurrent_adds_both_kept(client, tmp_path):
    path = tmp_path / "birthdays.json"
    path.write_text(json.dumps([{"name": "Petr", "day": 29, "month": 11, "year": 1996}]), encoding="utf-8")  # no ids
    base_a, base_b = base_of(client.get("/narozeniny").text), base_of(client.get("/narozeniny").text)
    assert base_a == base_b
    eva, jan = ("", "Eva", "1", "1", ""), ("", "Jan", "24", "6", "")
    a = client.post("/narozeniny", data=bday_form([petr_row(base_a), eva], base_a), follow_redirects=False)
    b = client.post("/narozeniny", data=bday_form([petr_row(base_b), jan], base_b), follow_redirects=False)
    assert (a.status_code, b.status_code) == (303, 303)
    assert [x.name for x in load_birthdays(path)] == ["Eva", "Jan", "Petr"]


def test_delete_and_add_at_once(client, tmp_path):
    path = tmp_path / "birthdays.json"
    save_birthdays(path, [PETR])
    base = base_of(client.get("/narozeniny").text)
    client.post("/narozeniny", data=bday_form([], base))  # A deletes Petr
    client.post("/narozeniny", data=bday_form([petr_row(base), ("", "Jan", "24", "6", "")], base))  # B adds Jan
    assert [x.name for x in load_birthdays(path)] == ["Jan"]


def _conflict(client, path):
    save_birthdays(path, [PETR])
    base = base_of(client.get("/narozeniny").text)
    client.post("/narozeniny", data=bday_form([petr_row(base, name="Petr Novák")], base))  # the other person
    return client.post("/narozeniny", data=bday_form([petr_row(base, year="1997")], base))  # me


def test_conflict_shows_409_and_keeps_file(client, tmp_path):
    path = tmp_path / "birthdays.json"
    r = _conflict(client, path)
    assert r.status_code == 409
    assert "Mezitím seznam upravil někdo jiný. Zkontroluj označené řádky a ulož znovu." in r.text
    assert "Mezitím ho někdo změnil na: Petr Novák, 29. 11. 1996." in r.text
    assert 'value="1997"' in r.text
    assert [(x.name, x.year) for x in load_birthdays(path)] == [("Petr Novák", 1996)]
    assert json.loads(base_of(r.text)) == json.loads(path.read_text(encoding="utf-8"))


def test_resave_after_conflict_saves_mine(client, tmp_path):
    path = tmp_path / "birthdays.json"
    r = _conflict(client, path)
    base = base_of(r.text)
    again = client.post("/narozeniny", data=bday_form([petr_row(base, year="1997")], base), follow_redirects=False)
    assert again.status_code == 303
    assert [(x.name, x.year) for x in load_birthdays(path)] == [("Petr", 1997)]


def test_missing_base_overwrites_like_before(client, tmp_path):
    path = tmp_path / "birthdays.json"
    save_birthdays(path, [PETR, JANA])
    r = client.post("/narozeniny", data=bday_form([("", "Eva", "1", "1", "")], None), follow_redirects=False)
    assert r.status_code == 303 and [x.name for x in load_birthdays(path)] == ["Eva"]


def test_error_keeps_base(client, tmp_path):
    save_birthdays(tmp_path / "birthdays.json", [PETR])
    base = base_of(client.get("/narozeniny").text)
    save_birthdays(tmp_path / "birthdays.json", [PETR, JANA])  # someone saves meanwhile
    r = client.post("/narozeniny", data=bday_form([("", "Eva", "31", "4", "")], base))
    assert r.status_code == 400 and base_of(r.text) == base


def test_unreadable_file_during_save_keeps_list(client, tmp_path):
    path = tmp_path / "birthdays.json"
    save_birthdays(path, [PETR, JANA])
    base = base_of(client.get("/narozeniny").text)
    path.write_text("{broken", encoding="utf-8")  # e.g. a hand edit with a typo, just as someone saves
    rows = [(e["id"], e["name"], str(e["day"]), str(e["month"]), str(e["year"] or "")) for e in json.loads(base)]
    r = client.post("/narozeniny", data=bday_form([*rows, ("", "Eva", "1", "1", "")], base), follow_redirects=False)
    assert r.status_code == 303
    assert [x.name for x in load_birthdays(path)] == ["Eva", "Petr", "Jana"]


def test_birthday_pages_are_not_cached(client, tmp_path):
    # Going Back to an already saved form must not resubmit its old base (duplicates, lost deletions).
    assert "no-store" in client.get("/narozeniny").headers["cache-control"]
    bad = client.post("/narozeniny", data=bday_form([("", "Eva", "31", "4", "")], "[]"))
    assert bad.status_code == 400 and "no-store" in bad.headers["cache-control"]
    conflict = _conflict(client, tmp_path / "birthdays.json")
    assert conflict.status_code == 409 and "no-store" in conflict.headers["cache-control"]


def test_birthday_form_is_not_restored(client):
    assert 'action="/narozeniny" novalidate autocomplete="off"' in client.get("/narozeniny").text


def _wait_for(condition, seconds=3.0):
    end = time_mod.monotonic() + seconds
    while not condition() and time_mod.monotonic() < end:
        time_mod.sleep(0.02)
    return condition()


def test_news_are_fetched_in_the_background_without_a_visit(tmp_path):
    c, calls = _make_with_news(tmp_path)
    with c:  # runs the app's startup and shutdown
        assert _wait_for((tmp_path / "news.json").exists)
    assert calls == [1]


def test_background_keeps_refreshing_and_survives_errors(tmp_path, monkeypatch):
    import app.main
    monkeypatch.setattr(app.main, "NEWS_REFRESH_S", 0.05)

    def boom():
        raise RuntimeError("unexpected")

    c, calls = _make_with_news(tmp_path, fetch=boom)
    with c:
        assert _wait_for(lambda: len(calls) >= 3)


def test_background_does_not_fetch_when_news_are_off(tmp_path, monkeypatch):
    import app.main
    monkeypatch.setattr(app.main, "NEWS_REFRESH_S", 0.05)
    c, calls = _make_with_news(tmp_path, show_news=False)
    with c:
        time_mod.sleep(0.3)
    assert calls == []
