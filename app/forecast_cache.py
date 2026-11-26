"""Keep the last successful forecast on disk so the page still works when Open-Meteo is down."""

import json
import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from app.models import Forecast, Location
from app.openmeteo import OpenMeteoError, parse_forecast

MAX_AGE = timedelta(minutes=15)

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ForecastResult:
    forecast: Forecast | None
    fetched_at: datetime | None  # aware UTC
    last_fetch_failed: bool


@dataclass(frozen=True)
class _Entry:
    forecast: Forecast
    raw: dict
    fetched_at: datetime
    last_fetch_failed: bool


def _same_place(data: dict, location: Location) -> bool:
    return (round(data["latitude"], 4), round(data["longitude"], 4)) == (
        round(location.latitude, 4), round(location.longitude, 4))


def _read(path: Path, location: Location) -> _Entry | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not _same_place(data, location):
            return None
        fetched_at = datetime.fromisoformat(data["fetched_at"])
        if fetched_at.tzinfo is None:
            return None
        return _Entry(
            forecast=parse_forecast(data["raw"]),
            raw=data["raw"],
            fetched_at=fetched_at,
            last_fetch_failed=bool(data["last_fetch_failed"]),
        )
    except (OSError, ValueError, KeyError, TypeError, OpenMeteoError):
        return None


def _write(path: Path, location: Location, raw: dict, fetched_at: datetime, failed: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps({
        "latitude": location.latitude,
        "longitude": location.longitude,
        "fetched_at": fetched_at.isoformat(),
        "last_fetch_failed": failed,
        "raw": raw,
    }), encoding="utf-8")
    os.replace(tmp, path)


def get_forecast(
    location: Location,
    cache_path: Path,
    fetch: Callable[[Location], dict],
    now: datetime,
    max_age: timedelta = MAX_AGE,
) -> ForecastResult:
    cached = _read(cache_path, location)
    if cached and now - cached.fetched_at < max_age:
        return ForecastResult(cached.forecast, cached.fetched_at, cached.last_fetch_failed)

    try:
        raw = fetch(location)
        forecast = parse_forecast(raw)
    except OpenMeteoError as exc:
        log.warning("Forecast fetch for %s failed: %s", location.name, exc)
        if cached is None:
            return ForecastResult(None, None, True)
        try:
            _write(cache_path, location, cached.raw, cached.fetched_at, True)
        except OSError:
            pass
        return ForecastResult(cached.forecast, cached.fetched_at, True)

    try:
        _write(cache_path, location, raw, now, False)
    except OSError:
        pass  # showing a fresh forecast matters more than caching it
    return ForecastResult(forecast, now, False)
