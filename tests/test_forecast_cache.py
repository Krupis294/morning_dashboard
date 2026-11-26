import json
import logging
from datetime import datetime, timedelta, timezone

import pytest

from app.forecast_cache import get_forecast
from app.models import Location
from app.openmeteo import OpenMeteoError
from tests.factories import PRAHA, raw_forecast

NOW = datetime(2026, 11, 26, 5, 45, tzinfo=timezone.utc)
BRNO = Location("Brno", "Jihomoravský kraj", "Česko", 49.1952, 16.608, "Europe/Prague")


class Fetch:
    def __init__(self, fail: bool = False):
        self.fail = fail
        self.calls = 0

    def __call__(self, location: Location) -> dict:
        self.calls += 1
        if self.fail:
            raise OpenMeteoError("down")
        return raw_forecast()


@pytest.fixture
def cache(tmp_path):
    return tmp_path / "data" / "forecast.json"


def test_fresh_cache_skips_fetch(cache):
    ok = Fetch()
    get_forecast(PRAHA, cache, ok, NOW)
    r = get_forecast(PRAHA, cache, ok, NOW + timedelta(minutes=10))
    assert ok.calls == 1
    assert r.forecast is not None and r.fetched_at == NOW and r.last_fetch_failed is False


def test_stale_cache_refetches(cache):
    ok = Fetch()
    get_forecast(PRAHA, cache, ok, NOW)
    later = NOW + timedelta(minutes=16)
    r = get_forecast(PRAHA, cache, ok, later)
    assert ok.calls == 2 and r.fetched_at == later and r.last_fetch_failed is False


def test_failed_fetch_falls_back_to_cache(cache):
    get_forecast(PRAHA, cache, Fetch(), NOW)
    fail = Fetch(fail=True)
    r = get_forecast(PRAHA, cache, fail, NOW + timedelta(hours=2))
    assert fail.calls == 1
    assert r.forecast is not None and r.fetched_at == NOW and r.last_fetch_failed is True


def test_failed_fetch_without_cache(cache):
    r = get_forecast(PRAHA, cache, Fetch(fail=True), NOW)
    assert r.forecast is None and r.fetched_at is None and r.last_fetch_failed is True


def test_cache_for_other_location_is_never_used(cache):
    get_forecast(PRAHA, cache, Fetch(), NOW)
    r = get_forecast(BRNO, cache, Fetch(fail=True), NOW + timedelta(minutes=1))
    assert r.forecast is None and r.fetched_at is None and r.last_fetch_failed is True

    get_forecast(PRAHA, cache, Fetch(), NOW)
    ok = Fetch()
    r = get_forecast(BRNO, cache, ok, NOW + timedelta(minutes=1))
    assert ok.calls == 1 and r.forecast is not None and r.fetched_at == NOW + timedelta(minutes=1)


def test_corrupted_cache_file_is_ignored(cache):
    cache.parent.mkdir(parents=True)
    cache.write_text("{nonsense")
    r = get_forecast(PRAHA, cache, Fetch(fail=True), NOW)
    assert r.forecast is None and r.fetched_at is None and r.last_fetch_failed is True
    ok = Fetch()
    r = get_forecast(PRAHA, cache, ok, NOW)
    assert ok.calls == 1 and r.forecast is not None and r.last_fetch_failed is False


def test_naive_fetched_at_is_ignored(cache):
    get_forecast(PRAHA, cache, Fetch(), NOW)
    data = json.loads(cache.read_text())
    data["fetched_at"] = "2026-11-26T05:45:00"
    cache.write_text(json.dumps(data))
    r = get_forecast(PRAHA, cache, Fetch(fail=True), NOW)
    assert r.forecast is None and r.last_fetch_failed is True


def test_fetch_failure_is_logged(cache, caplog):
    with caplog.at_level(logging.WARNING, logger="app.forecast_cache"):
        get_forecast(PRAHA, cache, Fetch(fail=True), NOW)
    assert "down" in caplog.text
