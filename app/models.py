"""Plain data types shared across the app."""

from dataclasses import dataclass, field
from datetime import date, datetime, time


@dataclass(frozen=True)
class Location:
    name: str
    admin1: str | None
    country: str | None
    latitude: float
    longitude: float
    timezone: str


@dataclass(frozen=True)
class Direction:
    name: str
    platforms: tuple[str, ...]


@dataclass(frozen=True)
class Stop:
    code: str  # DPO stop group code, e.g. "Z50146"
    directions: tuple[Direction, ...]


@dataclass(frozen=True)
class Settings:
    location: Location | None = None
    watch_until: time = time(17, 0)
    prob_threshold: int = 50
    mm_threshold: float = 0.3
    stops: tuple[Stop, ...] = ()
    show_news: bool = True


@dataclass(frozen=True)
class HourForecast:
    time: datetime  # aware, in the location's time zone
    temperature: float
    precip_probability: int
    precipitation: float
    snowfall: float
    weather_code: int


@dataclass(frozen=True)
class DayForecast:
    date: date
    temp_max: float
    temp_min: float
    sunrise: datetime
    sunset: datetime


@dataclass(frozen=True)
class CurrentWeather:
    time: datetime
    temperature: float
    apparent_temperature: float
    weather_code: int
    wind_speed: float  # km/h


@dataclass(frozen=True)
class Forecast:
    timezone: str
    current: CurrentWeather
    hours: tuple[HourForecast, ...]
    days: tuple[DayForecast, ...]


@dataclass(frozen=True)
class Birthday:
    name: str
    day: int
    month: int
    year: int | None  # None when the user left the year out
    id: str = field(default="", compare=False)  # stable across edits; "" for someone not saved yet
