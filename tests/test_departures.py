import time
from datetime import datetime, timedelta, timezone

import pytest

from app.departures import DepartureService, build_departures_view
from app.dpo import DpoError, StopBoard, parse_stop
from app.models import Direction, Stop
from tests.factories import NOW_TS, TREB, raw_stop, trip

NOW = datetime.fromtimestamp(NOW_TS, timezone.utc)


class Fetch:
    def __init__(self, fail: set[str] | None = None):
        self.fail = fail or set()
        self.calls: list[str] = []

    def __call__(self, code: str, now: datetime) -> StopBoard:
        self.calls.append(code)
        if code in self.fail:
            raise DpoError("down")
        return StopBoard(code, ())


def test_cache_within_ttl():
    fetch = Fetch()
    svc = DepartureService(fetch)
    svc.boards(["Z1"], NOW)
    svc.boards(["Z1"], NOW + timedelta(seconds=10))
    assert fetch.calls == ["Z1"]
    svc.boards(["Z1"], NOW + timedelta(seconds=21))
    assert fetch.calls == ["Z1", "Z1"]


def test_failed_stop_is_none_others_ok():
    r = DepartureService(Fetch(fail={"Z1"})).boards(["Z1", "Z2"], NOW)
    assert r["Z1"] is None and r["Z2"] == StopBoard("Z2", ())


def test_failure_is_not_cached():
    fetch = Fetch(fail={"Z1"})
    svc = DepartureService(fetch)
    svc.boards(["Z1"], NOW)
    fetch.fail.clear()
    r = svc.boards(["Z1"], NOW + timedelta(seconds=1))
    assert fetch.calls == ["Z1", "Z1"] and r["Z1"] == StopBoard("Z1", ())


def test_slow_stop_does_not_block_others():
    def fetch(code, now):
        if code == "SLOW":
            time.sleep(2)
        return StopBoard(code, ())

    svc = DepartureService(fetch, timeout=0.3)
    start = time.monotonic()
    r = svc.boards(["SLOW", "FAST"], NOW)
    assert time.monotonic() - start < 1.0
    assert r["SLOW"] is None and r["FAST"].name == "FAST"


def board(*trips):
    return parse_stop(raw_stop(list(trips)))


def test_rows_minutes_floor_and_hide_under_one():
    v = build_departures_view((TREB,), {"Z50146": board(
        trip("4", "Martinov", "1", 59), trip("8", "Poruba,vozovna", "1", 119),
        trip("7", "Výškovice", "2", 600, delay_s=125))}, NOW)
    poruba, centrum = v.stops[0].directions
    assert [(r.line, r.minutes) for r in poruba.rows] == [("8", 1)]
    assert poruba.rows[0].headsign == "Poruba, vozovna"
    assert centrum.rows[0].delay == 2 and centrum.rows[0].time == "21:38"
    assert centrum.rows[0].ts == NOW_TS + 600
    assert v.updated == "21:28" and v.stops[0].title == "Třebovická"
    assert (poruba.name, centrum.name) == ("Poruba", "Centrum")


def test_platform_match_is_exact():
    v = build_departures_view((Stop("Z1", (Direction("A", ("1",)),)),), {"Z1": board(trip("9", "X", "11", 300))}, NOW)
    assert v.stops[0].directions[0].rows == ()


def test_max_five_rows_sorted():
    trips = [trip(str(i), "X", "1", 60 * (10 - i) + 30) for i in range(8)]
    rows = build_departures_view((TREB,), {"Z50146": board(*trips)}, NOW).stops[0].directions[0].rows
    assert len(rows) == 5 and [r.minutes for r in rows] == sorted(r.minutes for r in rows)


def test_tram_position():
    def pos(in_s):
        v = build_departures_view((TREB,), {"Z50146": board(trip("4", "X", "1", in_s))}, NOW)
        return v.stops[0].directions[0].tram_pos

    assert pos(90) == pytest.approx(1 - 1 / 15) and pos(20 * 60) == 0.0
    assert build_departures_view((TREB,), {"Z50146": board()}, NOW).stops[0].directions[0].tram_pos is None


def test_failed_stop():
    s = build_departures_view((TREB,), {"Z50146": None}, NOW).stops[0]
    assert s.failed and s.title == "Z50146" and s.directions == ()
