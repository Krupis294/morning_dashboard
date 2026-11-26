"""Umbrella verdict: does it rain or snow in the watched window?"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

from app.models import Forecast, HourForecast, Settings
from app.weather_codes import is_snow

TOMORROW_WINDOW_START = time(6, 0)


class Kind(StrEnum):
    RAIN = "rain"
    SNOW = "snow"
    MIXED = "mixed"
    CLEAR = "clear"
    NO_DATA = "no_data"


@dataclass(frozen=True)
class Verdict:
    kind: Kind
    day: date
    is_tomorrow: bool
    window_start: datetime
    window_end: datetime
    start: datetime | None
    max_probability: int | None
    max_probability_at: datetime | None
    triggering: frozenset[datetime]


def _window(now: datetime, watch_until: time, tz: ZoneInfo) -> tuple[date, bool, datetime, datetime]:
    local_now = now.astimezone(tz)
    if local_now < datetime.combine(local_now.date(), watch_until, tz):
        day, is_tomorrow = local_now.date(), False
        start = local_now.replace(minute=0, second=0, microsecond=0)
    else:
        day, is_tomorrow = local_now.date() + timedelta(days=1), True
        start = datetime.combine(day, TOMORROW_WINDOW_START, tz)
    end = datetime.combine(day, watch_until, tz)
    if start >= end:  # watch time at or before 6:00: watch at least the hour before it
        start = (end - timedelta(hours=1)).replace(minute=0)
    return day, is_tomorrow, start, end


def _triggers(h: HourForecast, settings: Settings) -> bool:
    return h.precip_probability >= settings.prob_threshold or h.precipitation >= settings.mm_threshold


def _is_snow_hour(h: HourForecast) -> bool:
    return h.snowfall > 0 or is_snow(h.weather_code)


def evaluate(forecast: Forecast, settings: Settings, now: datetime) -> Verdict:
    tz = ZoneInfo(forecast.timezone)
    day, is_tomorrow, start, end = _window(now, settings.watch_until, tz)

    def verdict(kind: Kind, first=None, peak: HourForecast | None = None, triggering=frozenset()) -> Verdict:
        return Verdict(
            kind=kind, day=day, is_tomorrow=is_tomorrow, window_start=start, window_end=end,
            start=first,
            max_probability=peak.precip_probability if peak else None,
            max_probability_at=peak.time if peak else None,
            triggering=frozenset(triggering),
        )

    # Each hour is the slot [time, time + 1 h). The window holds every slot that starts
    # before the watch time, from the slot we are in now.
    last_slot = (end - timedelta(microseconds=1)).replace(minute=0, second=0, microsecond=0)
    available = {h.time for h in forecast.hours}
    if start not in available or last_slot not in available:
        return verdict(Kind.NO_DATA)

    window = [h for h in forecast.hours if start <= h.time < end]
    peak = max(window, key=lambda h: h.precip_probability)  # max() keeps the first on ties
    wet = [h for h in window if _triggers(h, settings)]
    if not wet:
        return verdict(Kind.CLEAR, peak=peak)

    snowy = [_is_snow_hour(h) for h in wet]
    kind = Kind.SNOW if all(snowy) else Kind.MIXED if any(snowy) else Kind.RAIN
    return verdict(kind, first=wet[0].time, peak=peak, triggering={h.time for h in wet})
