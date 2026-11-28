"""Turn settings + forecast into exactly what the dashboard template shows."""

import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from markupsafe import Markup

from app.birthdays import Upcoming, upcoming
from app.czech import format_date_compact, format_date_long, format_date_short, format_time, in_days
from app.forecast_cache import ForecastResult
from app.models import Birthday, Settings
from app.namedays import nameday_parts, upcoming_namedays
from app.verdict import Kind, Verdict, evaluate
from app.weather_codes import describe

STALE_AFTER = timedelta(hours=1)

HEADLINE_UMBRELLA = "Vezmi si deštník."
HEADLINE_CLEAR = "Deštník nech doma."
HEADLINE_NO_DATA = "Nemám předpověď."
SENTENCE_NO_DATA = "Open-Meteo teď neodpovídá. Zkus stránku obnovit za chvíli."

_WHAT = {Kind.RAIN: "prší", Kind.SNOW: "sněží", Kind.MIXED: "prší a sněží"}
_VERDICT_ICON = {
    Kind.RAIN: "ph-fill ph-umbrella",
    Kind.MIXED: "ph-fill ph-umbrella",
    Kind.SNOW: "ph ph-snowflake",
    Kind.NO_DATA: "ph ph-cloud-slash",
}


@dataclass(frozen=True)
class HourTile:
    label: str
    icon: str
    temp: str
    prob: str
    state: str  # "", "wet" or "out"
    is_end: bool


@dataclass(frozen=True)
class BirthdayRow:
    date_label: str  # "ne 29. 11."
    name: str
    what: str  # "30. narozeniny", or "narozeniny" without a year
    when: str  # "dnes", "zítra", "za 3 dny"
    is_today: bool


@dataclass(frozen=True)
class NamedayRow:
    when: str  # "dnes", "zítra" or ""
    date_label: str  # "čt 26. 11."
    name: str
    is_name: bool  # False on holidays such as Boží hod vánoční
    is_today: bool


@dataclass(frozen=True)
class DashboardView:
    city: str
    date_label: str
    nameday: tuple[str, str]  # ("Svátek má", "Xenie"); empty label on holidays
    birthday_chip: Markup | None  # "Zítra slaví <b>Petr</b> 30. narozeniny"; None without birthdays
    birthdays: tuple[BirthdayRow, ...]  # everyone, the nearest first
    namedays: tuple[NamedayRow, ...]  # today and the next 29 days
    day_tag: str | None
    kind: str
    icon: str
    headline: str
    sentence: Markup
    stale_note: str | None
    now_temp: str | None
    now_desc: str | None
    now_icon: str | None
    feels_like: str | None
    wind: str | None
    max_min: str | None
    sunrise: str | None
    sunset: str | None
    hours: tuple[HourTile, ...]
    watch_label: str


def _deg(value: float) -> str:
    return f"{math.floor(value + 0.5)}°"


def _icon(code: int) -> str:
    return "ph " + describe(code)[1]


def _sentence(v: Verdict, watch: str) -> Markup:
    prefix = "Zítra " if v.is_tomorrow else ""
    if v.kind == Kind.CLEAR:
        text = f"{prefix}do {watch} nejvýš <b>{v.max_probability} %</b> šance na srážky."
    else:
        text = (f"{prefix}od <b>{format_time(v.start)}</b> {_WHAT[v.kind]}, "
                f"nejvíc <b>{v.max_probability} %</b> v {format_time(v.max_probability_at)}. "
                f"Hlídám do {watch}.")
    return Markup(text[0].upper() + text[1:])


def _what(u: Upcoming) -> str:
    return f"{u.age}. narozeniny" if u.age is not None else "narozeniny"


def _birthday_chip(items: tuple[Upcoming, ...]) -> Markup | None:
    """Who celebrates next; everyone on that day when there are more of them."""
    if not items:
        return None
    first = [u for u in items if u.days == items[0].days]
    when = in_days(first[0].days)
    when = when[0].upper() + when[1:]
    if len(first) == 1:
        return Markup("{} slaví <b>{}</b> {}").format(when, first[0].birthday.name, _what(first[0]))
    people = [Markup("<b>{}</b>").format(u.birthday.name) + (f" ({u.age})" if u.age is not None else "")
              for u in first]
    return Markup("{} slaví narozeniny ").format(when) + Markup(", ").join(people[:-1]) + Markup(" a ") + people[-1]


def _birthday_rows(items: tuple[Upcoming, ...]) -> tuple[BirthdayRow, ...]:
    return tuple(
        BirthdayRow(format_date_compact(u.on), u.birthday.name, _what(u), in_days(u.days), u.days == 0)
        for u in items
    )


def build_dashboard_view(settings: Settings, result: ForecastResult, now: datetime,
                         birthdays: tuple[Birthday, ...] = ()) -> DashboardView:
    location = settings.location
    tz = ZoneInfo(location.timezone)
    local_now = now.astimezone(tz)
    watch = format_time(settings.watch_until)
    forecast = result.forecast
    verdict = evaluate(forecast, settings, now) if forecast else None

    coming = upcoming(birthdays, local_now.date())
    base = dict(
        city=location.name,
        date_label=format_date_long(local_now.date()),
        nameday=nameday_parts(local_now.date()),
        birthday_chip=_birthday_chip(coming),
        birthdays=_birthday_rows(coming),
        namedays=tuple(
            NamedayRow(in_days(i) if i < 2 else "", format_date_compact(e.day), e.name, e.is_name, i == 0)
            for i, e in enumerate(upcoming_namedays(local_now.date()))
        ),
        watch_label=f"do {watch}",
    )

    if verdict is None or verdict.kind == Kind.NO_DATA:
        return DashboardView(
            **base, day_tag=None, kind=Kind.NO_DATA.value, icon=_VERDICT_ICON[Kind.NO_DATA],
            headline=HEADLINE_NO_DATA, sentence=Markup(SENTENCE_NO_DATA), stale_note=None,
            now_temp=None, now_desc=None, now_icon=None, feels_like=None, wind=None,
            max_min=None, sunrise=None, sunset=None, hours=(),
        )

    current = forecast.current
    stale_note = None
    if result.last_fetch_failed and result.fetched_at and now - result.fetched_at > STALE_AFTER:
        stale_note = f"Předpověď z {format_time(result.fetched_at.astimezone(tz))}, novější se nepodařilo stáhnout."

    day = next((d for d in forecast.days if d.date == verdict.day), None)
    max_min = None
    if day:
        max_min = f"{'zítra ' if verdict.is_tomorrow else ''}max {_deg(day.temp_max)}, min {_deg(day.temp_min)}"

    end = verdict.window_end
    hours = tuple(
        HourTile(
            label=str(h.time.hour),
            icon=_icon(h.weather_code),
            temp=_deg(h.temperature),
            prob=f"{h.precip_probability} %",
            state="wet" if h.time in verdict.triggering else "out" if h.time >= end else "",
            is_end=h.time < end <= h.time + timedelta(hours=1),
        )
        for h in forecast.hours
        if h.time.date() == verdict.day and h.time >= verdict.window_start
    )

    umbrella = verdict.kind != Kind.CLEAR
    return DashboardView(
        **base,
        day_tag=f"Zítra, {format_date_short(verdict.day)}" if verdict.is_tomorrow else None,
        kind=verdict.kind.value,
        icon=_VERDICT_ICON[verdict.kind] if umbrella else _icon(current.weather_code),
        headline=HEADLINE_UMBRELLA if umbrella else HEADLINE_CLEAR,
        sentence=_sentence(verdict, watch),
        stale_note=stale_note,
        now_temp=_deg(current.temperature),
        now_desc=describe(current.weather_code)[0],
        now_icon=_icon(current.weather_code),
        feels_like=_deg(current.apparent_temperature),
        wind=f"{math.floor(current.wind_speed + 0.5)} km/h",
        max_min=max_min,
        sunrise=format_time(day.sunrise) if day else None,
        sunset=format_time(day.sunset) if day else None,
        hours=hours,
    )
