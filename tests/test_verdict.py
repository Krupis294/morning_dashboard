from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

from app.models import Settings
from app.openmeteo import parse_forecast
from app.verdict import Kind, evaluate
from tests.factories import PRAHA, RAIN_CODES, RAIN_PRECIP, RAIN_PROBS, raw_forecast

TZ = ZoneInfo("Europe/Prague")
S = Settings(location=PRAHA)


def at(h: int, m: int = 0, day: int = 26) -> datetime:
    return datetime(2026, 11, day, h, m, tzinfo=TZ)


def fc(**kw):
    return parse_forecast(raw_forecast(**kw))


def test_rain_in_window():
    v = evaluate(fc(probs=RAIN_PROBS, precip=RAIN_PRECIP, codes=RAIN_CODES), S, at(6, 45))
    assert v.kind == Kind.RAIN and not v.is_tomorrow
    assert v.window_start == at(6) and v.window_end == at(17)
    assert v.start == at(14)
    assert (v.max_probability, v.max_probability_at) == (75, at(15))
    assert v.triggering == {at(14), at(15), at(16)}  # 17:00-18:00 is after going home


def test_clear_reports_max_probability():
    v = evaluate(fc(probs={8: 15, 12: 10}), S, at(6, 45))
    assert v.kind == Kind.CLEAR and v.start is None
    assert (v.max_probability, v.max_probability_at) == (15, at(8))


def test_snow():
    v = evaluate(fc(probs={9: 60, 11: 60}, codes={9: 73, 11: 73}, snow={9: 0.5}), S, at(6, 45))
    assert v.kind == Kind.SNOW and v.start == at(9)


def test_mixed():
    v = evaluate(fc(probs={9: 60, 14: 70}, codes={9: 73, 14: 61}), S, at(6, 45))
    assert v.kind == Kind.MIXED


def test_mm_threshold_alone_triggers_inclusive():
    v = evaluate(fc(probs={10: 20}, precip={10: 0.3}), S, at(6, 45))
    assert v.kind == Kind.RAIN and v.start == at(10)


def test_probability_threshold_is_inclusive():
    assert evaluate(fc(probs={10: 50}), S, at(6, 45)).kind == Kind.RAIN


def test_rain_outside_window_is_ignored():
    assert evaluate(fc(probs={5: 90, 17: 90}), S, at(6, 45)).kind == Kind.CLEAR


def test_after_watch_until_uses_tomorrow_from_six():
    v = evaluate(fc(probs={24 + 14: 70}), S, at(20, 10))
    assert v.is_tomorrow and v.day == date(2026, 11, 27)
    assert v.window_start == at(6, day=27) and v.window_end == at(17, day=27)
    assert v.kind == Kind.RAIN and v.start == at(14, day=27)


def test_exactly_at_watch_until_switches_to_tomorrow():
    assert evaluate(fc(), S, at(17, 0)).is_tomorrow


def test_watch_until_before_six():
    s = Settings(location=PRAHA, watch_until=time(5, 0))
    v = evaluate(fc(), s, at(20, 0))
    assert (v.window_start, v.window_end) == (at(4, day=27), at(5, day=27))


def test_no_data_when_forecast_does_not_cover_window():
    v = evaluate(fc(day=date(2026, 11, 24)), S, at(6, 45))
    assert v.kind == Kind.NO_DATA and v.triggering == frozenset()


def test_now_in_utc_is_converted():
    v = evaluate(fc(probs=RAIN_PROBS), S, at(6, 45).astimezone(timezone.utc))
    assert v.window_start == at(6)


def test_rain_just_before_non_round_watch_time():
    s = Settings(location=PRAHA, watch_until=time(17, 30))
    v = evaluate(fc(probs={17: 80}), s, at(6, 45))
    assert v.kind == Kind.RAIN and v.start == at(17)
