"""Open-Meteo forecast and geocoding client (no API key needed)."""

from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx

from app.models import CurrentWeather, DayForecast, Forecast, HourForecast, Location

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
TIMEOUT = 5.0

_CURRENT = "temperature_2m,apparent_temperature,weather_code,wind_speed_10m"
_HOURLY = "temperature_2m,precipitation_probability,precipitation,snowfall,weather_code"
_DAILY = "temperature_2m_max,temperature_2m_min,sunrise,sunset"


class OpenMeteoError(Exception):
    """Open-Meteo could not be reached or returned unusable data."""


def _num(value, default=0.0) -> float:
    return default if value is None else float(value)


def parse_forecast(raw: dict) -> Forecast:
    try:
        tz_name = raw["timezone"]
        tz = ZoneInfo(tz_name)

        def local(s: str) -> datetime:
            return datetime.fromisoformat(s).replace(tzinfo=tz)

        cur = raw["current"]
        current = CurrentWeather(
            time=local(cur["time"]),
            temperature=_num(cur["temperature_2m"]),
            apparent_temperature=_num(cur["apparent_temperature"]),
            weather_code=int(_num(cur["weather_code"])),
            wind_speed=_num(cur["wind_speed_10m"]),
        )

        # Open-Meteo reports precipitation, its probability, snowfall and the weather code
        # for the hour *before* each timestamp. Each HourForecast is the slot starting at
        # its time, so it takes those values from the next timestamp. Temperature is an
        # instant value and stays with its own timestamp.
        h = raw["hourly"]
        times = h["time"]
        hours = tuple(
            HourForecast(
                time=local(times[i]),
                temperature=_num(h["temperature_2m"][i]),
                precip_probability=int(_num(h["precipitation_probability"][i + 1])),
                precipitation=_num(h["precipitation"][i + 1]),
                snowfall=_num(h["snowfall"][i + 1]),
                weather_code=int(_num(h["weather_code"][i + 1])),
            )
            for i in range(len(times) - 1)
        )

        d = raw["daily"]
        days = tuple(
            DayForecast(
                date=date.fromisoformat(t),
                temp_max=_num(d["temperature_2m_max"][i]),
                temp_min=_num(d["temperature_2m_min"][i]),
                sunrise=local(d["sunrise"][i]),
                sunset=local(d["sunset"][i]),
            )
            for i, t in enumerate(d["time"])
        )
    except (KeyError, IndexError, TypeError, ValueError, ZoneInfoNotFoundError) as exc:
        raise OpenMeteoError(f"Unexpected forecast payload: {exc!r}") from exc
    return Forecast(timezone=tz_name, current=current, hours=hours, days=days)


class OpenMeteoClient:
    def __init__(self, http: httpx.Client):
        self._http = http

    def _get(self, url: str, params: dict) -> dict:
        try:
            response = self._http.get(url, params=params, timeout=TIMEOUT)
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise OpenMeteoError(str(exc)) from exc
        if not isinstance(data, dict):
            raise OpenMeteoError("Response is not a JSON object")
        return data

    def forecast(self, location: Location) -> dict:
        return self._get(FORECAST_URL, {
            "latitude": location.latitude,
            "longitude": location.longitude,
            "current": _CURRENT,
            "hourly": _HOURLY,
            "daily": _DAILY,
            "timezone": "auto",
            "forecast_days": 2,
        })

    def search(self, query: str) -> list[Location]:
        data = self._get(GEOCODING_URL, {"name": query, "count": 5, "language": "cs", "format": "json"})
        return [
            Location(
                name=r["name"],
                admin1=r.get("admin1"),
                country=r.get("country"),
                latitude=float(r["latitude"]),
                longitude=float(r["longitude"]),
                timezone=r["timezone"],
            )
            for r in data.get("results", [])
            if {"name", "latitude", "longitude", "timezone"} <= r.keys()
        ]
