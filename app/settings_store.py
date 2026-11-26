"""Load, save and validate the user's settings (one JSON file on the server)."""

import json
import os
import re
from collections.abc import Mapping
from dataclasses import asdict
from datetime import time
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.models import Direction, Location, Settings, Stop

ERR_CITY = "Vyber město ze seznamu."
ERR_TIME = "Vyber platný čas."
ERR_PROB = "Zadej číslo od 0 do 100."
ERR_MM = "Zadej číslo od 0,1 do 10."
ERR_STOP_CODE = "Zadej kód zastávky, třeba Z50146."
ERR_PLATFORMS = "Zadej čísla nástupišť oddělená čárkou."
ERR_DIR_NAME = "Zadej název směru."
ERR_NO_DIRS = "Přidej aspoň jeden směr."

_STOP_CODE_RE = re.compile(r"^[A-Za-z0-9]{2,20}$")
_PLATFORM_RE = re.compile(r"^[A-Za-z0-9]{1,5}$")
_STOP_FIELD_RE = re.compile(r"^stop-(\d+)-code$")
_DIR_FIELD_RE = re.compile(r"^stop-(\d+)-dir-(\d+)-(platforms|name)$")

_TIME_RE = re.compile(r"^\d{1,2}:\d{2}$")


def _parse_time(value: str) -> time:
    if not _TIME_RE.match(value):
        raise ValueError(value)
    hours, minutes = value.split(":")
    return time(int(hours), int(minutes))


def _load_stops(raw) -> tuple[Stop, ...]:
    """Stops are optional: a damaged list must not cost the user their city and thresholds."""
    try:
        return tuple(
            Stop(code=str(st["code"]), directions=tuple(
                Direction(name=str(d["name"]), platforms=tuple(str(p) for p in d["platforms"]))
                for d in st["directions"]))
            for st in raw or []
        )
    except (KeyError, TypeError, ValueError):
        return ()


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
            stops=_load_stops(data.get("stops")),
            show_news=data.get("show_news", True) is True,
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
        "show_news": settings.show_news,
        "stops": [
            {"code": st.code, "directions": [{"name": d.name, "platforms": list(d.platforms)} for d in st.directions]}
            for st in settings.stops
        ],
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


def stops_form_values(form: Mapping[str, str]) -> list[dict]:
    """Group stop-* form fields by their indices, sorted numerically, keeping raw text."""
    stops: dict[int, dict] = {}
    for key, value in form.items():
        if m := _STOP_FIELD_RE.match(key):
            stops.setdefault(int(m[1]), {"dirs": {}})["code"] = value
        elif m := _DIR_FIELD_RE.match(key):
            dirs = stops.setdefault(int(m[1]), {"dirs": {}})["dirs"]
            dirs.setdefault(int(m[2]), {})[m[3]] = value
    return [
        {"key": str(i), "code": st.get("code", ""), "directions": [
            {"key": str(j), "platforms": d.get("platforms", ""), "name": d.get("name", "")}
            for j, d in sorted(st["dirs"].items())]}
        for i, st in sorted(stops.items())
    ]


def stops_to_values(stops: tuple[Stop, ...]) -> list[dict]:
    return [
        {"key": str(i), "code": st.code, "directions": [
            {"key": str(j), "platforms": ", ".join(d.platforms), "name": d.name}
            for j, d in enumerate(st.directions)]}
        for i, st in enumerate(stops)
    ]


def parse_stops_form(form: Mapping[str, str]) -> tuple[tuple[Stop, ...], dict[str, str]]:
    errors: dict[str, str] = {}
    stops: list[Stop] = []
    for st in stops_form_values(form):
        i, code = st["key"], st["code"].strip().upper()
        rows = [d for d in st["directions"] if d["platforms"].strip() or d["name"].strip()]
        if not code and not rows:
            continue  # an empty card the user did not fill in
        if not _STOP_CODE_RE.match(code):
            errors[f"stop-{i}-code"] = ERR_STOP_CODE
        if not rows:
            errors[f"stop-{i}-dirs"] = ERR_NO_DIRS
        directions = []
        for d in rows:
            prefix = f"stop-{i}-dir-{d['key']}"
            platforms = tuple(p.strip().upper() for p in d["platforms"].split(","))
            if not all(_PLATFORM_RE.match(p) for p in platforms):
                errors[f"{prefix}-platforms"] = ERR_PLATFORMS
            name = d["name"].strip()
            if not name:
                errors[f"{prefix}-name"] = ERR_DIR_NAME
            directions.append(Direction(name=name, platforms=platforms))
        stops.append(Stop(code=code, directions=tuple(directions)))
    return tuple(stops), errors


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

    stops, stop_errors = parse_stops_form(form)
    errors.update(stop_errors)

    if errors:
        return None, errors
    return Settings(location=location, watch_until=watch_until, prob_threshold=prob, mm_threshold=mm,
                    stops=stops, show_news=form.get("show_news") == "on"), {}
