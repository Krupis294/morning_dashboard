import time
from datetime import datetime, timedelta, timezone

from app.departures import DepartureService
from app.dpo import DpoError, StopBoard
from tests.factories import NOW_TS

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
