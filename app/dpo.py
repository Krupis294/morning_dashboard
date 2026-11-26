"""Departures from Dopravní podnik Ostrava.

Uses the internal API behind dashboard.dpo.cz (the same one the old ESP32 board used).
It is not an official public API and may change or disappear at any time.
"""

import json
from dataclasses import dataclass
from datetime import datetime, timezone

import httpx

API_URL = "https://dashboard.dpo.cz/api/server"
HEADERS = {
    "Content-Type": "application/json",
    "Origin": "https://dashboard.dpo.cz",
    "Referer": "https://dashboard.dpo.cz/apps/departures",
}


class DpoError(Exception):
    """DPO could not be reached or returned unusable data."""


@dataclass(frozen=True)
class Trip:
    line: str
    headsign: str
    platform: str
    scheduled: datetime  # aware UTC
    realtime: datetime  # aware UTC


@dataclass(frozen=True)
class StopBoard:
    name: str
    trips: tuple[Trip, ...]


def _ts(value) -> datetime:
    ts = int(value)
    if ts > 1_000_000_000_000:  # some responses use milliseconds
        ts //= 1000
    return datetime.fromtimestamp(ts, timezone.utc)


def _trip(t: dict) -> Trip:
    scheduled = t.get("scheduledDeparture")
    realtime = t.get("realtimeDeparture")
    if realtime is None:
        realtime = scheduled  # no live position yet: trust the timetable
    if scheduled is None:
        scheduled = realtime
    return Trip(
        line=str(t["shortName"]),
        headsign=str(t.get("headsign") or ""),
        platform=str(t.get("platform") or ""),
        scheduled=_ts(scheduled),
        realtime=_ts(realtime),
    )


def parse_stop(raw: dict) -> StopBoard:
    try:
        if raw["status"] != "ok":
            raise DpoError(f"DPO status {raw['status']!r}: {raw.get('err_msg')}")
        stop = raw["data"]["stop"]
        name = str(stop["name"])
        trips = []
        for t in stop.get("trips") or []:
            try:
                trips.append(_trip(t))
            except (KeyError, TypeError, ValueError, OverflowError):
                continue  # one odd trip must not hide the whole stop
        return StopBoard(name=name, trips=tuple(trips))
    except (KeyError, TypeError) as exc:
        raise DpoError(f"Unexpected DPO payload: {exc!r}") from exc


class DpoClient:
    def __init__(self, http: httpx.Client):
        self._http = http

    def stop(self, code: str, now: datetime, timeout: float = 4.0) -> StopBoard:
        payload = {
            "endpoint": (f"navi/group/stoptimes?numberOfDepartures=30&groupID={code}"
                         f"&startTime={int(now.timestamp())}&lineID="),
            "apiMethod": "GET",
            "data": {},
        }
        try:
            response = self._http.post(API_URL, content=json.dumps(payload), headers=HEADERS, timeout=timeout)
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise DpoError(str(exc)) from exc
        if not isinstance(data, dict):
            raise DpoError("Response is not a JSON object")
        return parse_stop(data)
