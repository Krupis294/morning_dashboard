from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
import pytest

from app.openmeteo import OpenMeteoClient, OpenMeteoError, parse_forecast
from tests.factories import PRAHA, RAIN_PROBS, raw_forecast


def _client(handler) -> OpenMeteoClient:
    return OpenMeteoClient(httpx.Client(transport=httpx.MockTransport(handler)))


def test_parse_forecast_builds_aware_hours():
    f = parse_forecast(raw_forecast(probs=RAIN_PROBS))
    assert len(f.hours) == 47  # the last timestamp has no following hour
    h = f.hours[15]
    assert h.time == datetime(2026, 11, 26, 15, tzinfo=ZoneInfo("Europe/Prague"))
    assert h.precip_probability == 75
    assert f.days[0].sunrise.hour == 7 and f.days[0].sunrise.minute == 29
    assert f.current.wind_speed == 14.0


def test_slot_takes_precipitation_from_next_timestamp():
    raw = raw_forecast()
    raw["hourly"]["precipitation_probability"][15] = 99  # reported at 15:00, means 14:00-15:00
    raw["hourly"]["temperature_2m"][14] = -5.0  # instant value at 14:00
    h = parse_forecast(raw).hours[14]
    assert h.time.hour == 14 and h.precip_probability == 99 and h.temperature == -5.0


def test_null_values_become_zero():
    raw = raw_forecast()
    raw["hourly"]["precipitation_probability"][11] = None
    raw["hourly"]["precipitation"][11] = None
    h = parse_forecast(raw).hours[10]
    assert h.precip_probability == 0 and h.precipitation == 0.0


def test_parse_rejects_broken_payload():
    with pytest.raises(OpenMeteoError):
        parse_forecast({"hourly": {}})


def test_forecast_request_params():
    seen = {}

    def handler(request):
        seen.update(request.url.params)
        return httpx.Response(200, json=raw_forecast())

    _client(handler).forecast(PRAHA)
    assert seen["timezone"] == "auto" and seen["forecast_days"] == "2"
    assert "precipitation_probability" in seen["hourly"]


def test_forecast_http_error_raises():
    with pytest.raises(OpenMeteoError):
        _client(lambda r: httpx.Response(503)).forecast(PRAHA)


def test_search_maps_results():
    payload = {"results": [{"name": "Praha", "admin1": "Hlavní město Praha", "country": "Česko",
                            "latitude": 50.088, "longitude": 14.4208, "timezone": "Europe/Prague"}]}
    assert _client(lambda r: httpx.Response(200, json=payload)).search("Prah") == [PRAHA]


def test_search_without_results_key_is_empty():
    assert _client(lambda r: httpx.Response(200, json={})).search("xyzxyz") == []
