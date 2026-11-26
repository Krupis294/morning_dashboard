"""Load, save and validate the user's settings (one JSON file on the server)."""

import json
import os
import re
from collections.abc import Mapping
from dataclasses import asdict
from datetime import time
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.models import Location, Settings

ERR_CITY = "Vyber město ze seznamu."
ERR_TIME = "Vyber platný čas."
ERR_PROB = "Zadej číslo od 0 do 100."
ERR_MM = "Zadej číslo od 0,1 do 10."

_TIME_RE = re.compile(r"^\d{1,2}:\d{2}$")


def _parse_time(value: str) -> time:
    if not _TIME_RE.match(value):
        raise ValueError(value)
    hours, minutes = value.split(":")
    return time(int(hours), int(minutes))


def load_settings(path: Path) -> Settings:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        loc = data["location"]
        location = Location(**loc) if loc else None
        if location:
            ZoneInfo(location.timezone)  # a hand-edited, unknown zone must not break the page
        return Settings(
            location=location,
            watch_until=_parse_time(data["watch_until"]),
            prob_threshold=int(data["prob_threshold"]),
            mm_threshold=float(data["mm_threshold"]),
        )
    except (OSError, ValueError, KeyError, TypeError, ZoneInfoNotFoundError):
        return Settings()


def save_settings(path: Path, settings: Settings) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "location": asdict(settings.location) if settings.location else None,
        "watch_until": f"{settings.watch_until.hour:02d}:{settings.watch_until.minute:02d}",
        "prob_threshold": settings.prob_threshold,
        "mm_threshold": settings.mm_threshold,
    }
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _parse_location(form: Mapping[str, str]) -> Location:
    name = form.get("city_name", "").strip()
    tz = form.get("city_timezone", "").strip()
    if not name or not tz:
        raise ValueError("missing city")
    ZoneInfo(tz)  # raises for unknown or malformed zones
    lat = float(form.get("city_latitude", ""))
    lon = float(form.get("city_longitude", ""))
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("coordinates out of range")
    return Location(
        name=name,
        admin1=form.get("city_admin1", "").strip() or None,
        country=form.get("city_country", "").strip() or None,
        latitude=lat,
        longitude=lon,
        timezone=tz,
    )


def parse_settings_form(form: Mapping[str, str]) -> tuple[Settings | None, dict[str, str]]:
    errors: dict[str, str] = {}

    try:
        location = _parse_location(form)
    except (ValueError, ZoneInfoNotFoundError):
        errors["city"] = ERR_CITY

    try:
        watch_until = time(int(form.get("watch_hour", "").strip()), int(form.get("watch_minute", "").strip()))
    except ValueError:
        errors["watch_until"] = ERR_TIME

    try:
        prob = int(form.get("prob_threshold", "").strip())
        if not 0 <= prob <= 100:
            raise ValueError(prob)
    except ValueError:
        errors["prob_threshold"] = ERR_PROB

    try:
        mm = float(form.get("mm_threshold", "").strip().replace(",", "."))
        if not 0.1 <= mm <= 10:
            raise ValueError(mm)
    except ValueError:
        errors["mm_threshold"] = ERR_MM

    if errors:
        return None, errors
    return Settings(location=location, watch_until=watch_until, prob_threshold=prob, mm_threshold=mm), {}
