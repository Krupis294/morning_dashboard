from datetime import datetime
from zoneinfo import ZoneInfo

from app.forecast_cache import ForecastResult
from app.models import Settings
from app.openmeteo import parse_forecast
from app.view import build_dashboard_view
from tests.factories import PRAHA, RAIN_CODES, RAIN_PRECIP, RAIN_PROBS, raw_forecast

TZ = ZoneInfo("Europe/Prague")


def at(h: int, m: int = 0, day: int = 26) -> datetime:
    return datetime(2026, 11, day, h, m, tzinfo=TZ)


def view_for(now, failed=False, fetched_at=None, **forecast_kw):
    result = ForecastResult(parse_forecast(raw_forecast(**forecast_kw)), fetched_at or now, failed)
    return build_dashboard_view(Settings(location=PRAHA), result, now)


def test_rain_view():
    v = view_for(at(6, 45), probs=RAIN_PROBS, precip=RAIN_PRECIP, codes=RAIN_CODES)
    assert v.headline == "Vezmi si deštník."
    assert str(v.sentence) == "Od <b>14:00</b> prší, nejvíc <b>75 %</b> v 15:00. Hlídám do 17:00."
    assert v.date_label == "čtvrtek 26. listopadu" and v.day_tag is None
    assert v.hours[0].label == "6" and v.hours[-1].label == "23"
    assert [t.label for t in v.hours if t.state == "wet"] == ["14", "15", "16"]
    assert [t.label for t in v.hours if t.is_end] == ["16"]
    assert v.hours[11].state == "out"  # 17:00-18:00
    assert v.max_min == "max 6°, min 1°" and v.feels_like == "-1°" and v.wind == "14 km/h"
    assert v.icon == "ph-fill ph-umbrella" and v.hours[0].icon == "ph ph-cloud"
    assert v.watch_label == "do 17:00"


def test_snow_and_mixed_sentences():
    snow = view_for(at(6, 45), probs={9: 60, 11: 60}, codes={9: 73, 11: 73})
    assert str(snow.sentence) == "Od <b>9:00</b> sněží, nejvíc <b>60 %</b> v 9:00. Hlídám do 17:00."
    assert snow.icon == "ph ph-snowflake"
    mixed = view_for(at(6, 45), probs={9: 60, 14: 70}, codes={9: 73, 14: 61})
    assert str(mixed.sentence).startswith("Od <b>9:00</b> prší a sněží,")


def test_clear_view():
    v = view_for(at(6, 45), probs={8: 15})
    assert v.headline == "Deštník nech doma."
    assert str(v.sentence) == "Do 17:00 nejvýš <b>15 %</b> šance na srážky."
    assert v.kind == "clear" and v.icon == "ph ph-cloud"


def test_tomorrow_view():
    v = view_for(at(20, 10), probs={24 + 9: 20})
    assert v.day_tag == "Zítra, pátek 27. 11."
    assert str(v.sentence) == "Zítra do 17:00 nejvýš <b>20 %</b> šance na srážky."
    assert v.max_min.startswith("zítra max")
    assert v.hours[0].label == "6" and v.date_label == "čtvrtek 26. listopadu"


def test_tomorrow_rain_sentence():
    v = view_for(at(20, 10), probs={24 + 14: 70})
    assert str(v.sentence) == "Zítra od <b>14:00</b> prší, nejvíc <b>70 %</b> v 14:00. Hlídám do 17:00."


def test_stale_note_only_after_one_hour():
    old = view_for(at(6, 45), failed=True, fetched_at=at(5, 30))
    assert old.stale_note == "Předpověď z 5:30, novější se nepodařilo stáhnout."
    assert view_for(at(6, 45), failed=True, fetched_at=at(6, 20)).stale_note is None


def test_no_data_view():
    v = build_dashboard_view(Settings(location=PRAHA), ForecastResult(None, None, True), at(6, 45))
    assert v.headline == "Nemám předpověď."
    assert str(v.sentence) == "Open-Meteo teď neodpovídá. Zkus stránku obnovit za chvíli."
    assert v.hours == () and v.now_temp is None and v.kind == "no_data"
    assert v.icon == "ph ph-cloud-slash" and v.date_label == "čtvrtek 26. listopadu"


def test_stale_cache_not_covering_window_is_no_data():
    v = view_for(at(6, 45), day=datetime(2026, 11, 24).date())
    assert v.kind == "no_data" and v.hours == () and v.max_min is None


def test_nameday_under_date():
    assert view_for(at(6, 45)).nameday == ("Svátek má", "Artur")  # 26. 11.
    assert view_for(at(20, 10)).nameday == ("Svátek má", "Artur")  # evening mode keeps today's date
    no_data = build_dashboard_view(Settings(location=PRAHA), ForecastResult(None, None, True), at(6, 45))
    assert no_data.nameday == ("Svátek má", "Artur")
