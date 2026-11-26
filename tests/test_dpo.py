import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.dpo import DpoClient, DpoError, parse_stop
from tests.factories import NOW_TS, raw_stop, trip


def _client(handler) -> DpoClient:
    return DpoClient(httpx.Client(transport=httpx.MockTransport(handler)))


def test_parse_stop():
    b = parse_stop(raw_stop([trip("8", "Poruba,vozovna", "1", 300, delay_s=65)]))
    assert b.name == "Třebovická"
    t = b.trips[0]
    assert (t.line, t.headsign, t.platform) == ("8", "Poruba,vozovna", "1")
    assert t.realtime == datetime.fromtimestamp(NOW_TS + 300, timezone.utc)
    assert t.realtime - t.scheduled == timedelta(seconds=65)


def test_millisecond_timestamps():
    t = parse_stop(raw_stop([trip("4", "Martinov", "1", 120, ms=True)])).trips[0]
    assert t.realtime == datetime.fromtimestamp(NOW_TS + 120, timezone.utc)


def test_error_status_raises():
    with pytest.raises(DpoError):
        parse_stop(raw_stop([], status="error"))
    with pytest.raises(DpoError):
        parse_stop({"status": "ok", "data": {}})


def test_request_shape():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        seen["origin"] = request.headers["origin"]
        return httpx.Response(200, json=raw_stop([]))

    _client(handler).stop("Z50146", datetime.fromtimestamp(NOW_TS, timezone.utc))
    assert seen["url"] == "https://dashboard.dpo.cz/api/server"
    assert seen["origin"] == "https://dashboard.dpo.cz"
    assert seen["body"]["endpoint"] == \
        f"navi/group/stoptimes?numberOfDepartures=30&groupID=Z50146&startTime={NOW_TS}&lineID="


def test_http_error_raises():
    with pytest.raises(DpoError):
        _client(lambda r: httpx.Response(502)).stop("Z1", datetime.now(timezone.utc))


def test_bad_trip_is_skipped_not_the_whole_stop():
    good = trip("8", "Poruba,vozovna", "1", 300)
    bad = {**trip("4", "Martinov", "1", 120), "realtimeDeparture": None, "scheduledDeparture": None}
    assert [t.line for t in parse_stop(raw_stop([bad, good])).trips] == ["8"]


def test_missing_realtime_falls_back_to_scheduled():
    t = {**trip("4", "Martinov", "1", 120), "realtimeDeparture": None}
    assert parse_stop(raw_stop([t])).trips[0].realtime == datetime.fromtimestamp(NOW_TS + 120, timezone.utc)


def test_null_trips_means_no_departures():
    raw = raw_stop([])
    raw["data"]["stop"]["trips"] = None
    assert parse_stop(raw).trips == ()
