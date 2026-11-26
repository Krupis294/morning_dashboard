"""Test data shaped like real Open-Meteo responses."""

from datetime import date, timedelta

from app.models import Direction, Location, Stop

PRAHA = Location("Praha", "Hlavní město Praha", "Česko", 50.088, 14.4208, "Europe/Prague")

# Scenario from the approved mockup: rain from 14:00, peak 75 % at 15:00.
RAIN_PROBS = {6: 10, 7: 10, 8: 15, 9: 20, 10: 25, 11: 30, 12: 40, 13: 45, 14: 70,
              15: 75, 16: 65, 17: 50, 18: 35, 19: 25, 20: 20, 21: 15, 22: 10}
RAIN_PRECIP = {14: 0.8, 15: 1.2, 16: 0.9, 17: 0.4}
RAIN_CODES = {13: 61, 14: 61, 15: 61, 16: 61, 17: 61}

HOURS = 48


def raw_forecast(
    day: date = date(2026, 11, 26),
    probs: dict[int, int] | None = None,
    precip: dict[int, float] | None = None,
    codes: dict[int, int] | None = None,
    snow: dict[int, float] | None = None,
    tz: str = "Europe/Prague",
    current_time: str = "06:45",
) -> dict:
    """Build a forecast payload.

    Dict keys are the hour slot an amount belongs to, as offsets from midnight of `day`:
    key 14 means 14:00-15:00. Open-Meteo reports precipitation, its probability, snowfall
    and the weather code for the hour *before* each timestamp, so key 14 lands on the
    15:00 timestamp. Temperatures are instant values at the timestamp.
    """
    probs, precip, codes, snow = probs or {}, precip or {}, codes or {}, snow or {}
    times = []
    for i in range(HOURS):
        d = day + timedelta(days=i // 24)
        times.append(f"{d.isoformat()}T{i % 24:02d}:00")
    days = [day, day + timedelta(days=1)]
    return {
        "latitude": 50.08,
        "longitude": 14.42,
        "timezone": tz,
        "current": {
            "time": f"{day.isoformat()}T{current_time}",
            "temperature_2m": 2.0,
            "apparent_temperature": -1.0,
            "weather_code": 3,
            "wind_speed_10m": 14.0,
        },
        "hourly": {
            "time": times,
            "temperature_2m": [3.0] * HOURS,
            "precipitation_probability": [probs.get(i - 1, 0) for i in range(HOURS)],
            "precipitation": [precip.get(i - 1, 0.0) for i in range(HOURS)],
            "snowfall": [snow.get(i - 1, 0.0) for i in range(HOURS)],
            "weather_code": [codes.get(i - 1, 3) for i in range(HOURS)],
        },
        "daily": {
            "time": [d.isoformat() for d in days],
            "temperature_2m_max": [6.0, 6.0],
            "temperature_2m_min": [1.0, 1.0],
            "sunrise": [f"{d.isoformat()}T07:29" for d in days],
            "sunset": [f"{d.isoformat()}T16:04" for d in days],
        },
    }

# A valid settings form submission for PRAHA with default thresholds.
VALID = {"city_name": "Praha", "city_admin1": "Hlavní město Praha", "city_country": "Česko",
         "city_latitude": "50.088", "city_longitude": "14.4208", "city_timezone": "Europe/Prague",
         "watch_hour": "17", "watch_minute": "0", "prob_threshold": "50", "mm_threshold": "0.3",
         "show_news": "on"}

TREB = Stop("Z50146", (Direction("Poruba", ("1",)), Direction("Centrum", ("2",))))
STOP_FORM = {"stop-0-code": "Z50146", "stop-0-dir-0-platforms": "1", "stop-0-dir-0-name": "Poruba",
             "stop-0-dir-1-platforms": "2", "stop-0-dir-1-name": "Centrum"}

# DPO departures API (dashboard.dpo.cz). NOW_TS is 2026-11-26 21:48:55 in Prague.
NOW_TS = 1795726135


def trip(line: str, headsign: str, platform: str, in_s: int, delay_s: int = 0, ms: bool = False) -> dict:
    realtime = NOW_TS + in_s
    scheduled = realtime - delay_s
    k = 1000 if ms else 1
    return {"shortName": line, "headsign": headsign, "platform": platform, "mode": "TRAM",
            "scheduledDeparture": scheduled * k, "realtimeDeparture": realtime * k,
            "departureDelay": None, "serviceDay": 1795647600}


def raw_stop(trips: list[dict], name: str = "Třebovická", status: str = "ok") -> dict:
    return {"status": status, "err_msg": "", "err_code": 0,
            "data": {"stop": {"name": name, "id": "Z50146", "trips": trips}}}

# The Hacker News RSS feed.
THN_IMG = "https://blogger.googleusercontent.com/img/b/R29vZ2xl/AVvXsE/s1600/gitcat.jpg"


def rss_item(title="North Korea-Linked PolinRider Poisons Over 7,600 GitHub Repositories",
             link="https://thehackernews.com/2026/11/north-korea-linked-polinrider-poisons.html",
             pub="Thu, 26 Nov 2026 20:43:41 +0530",
             desc="The threat actors behind the PolinRider campaign have been observed planting a Python loader.",
             image=THN_IMG) -> dict:
    return {"title": title, "link": link, "pub": pub, "desc": desc, "image": image}


def rss(items: list[dict]) -> bytes:
    from xml.sax.saxutils import escape
    parts = []
    for it in items:
        enclosure = f'<enclosure url="{escape(it["image"])}" type="image/jpeg" length="1"/>' if it["image"] else ""
        link = f"<link>{escape(it['link'])}</link>" if it["link"] is not None else ""
        parts.append(f"<item><title>{escape(it['title'])}</title>{link}<pubDate>{it['pub']}</pubDate>"
                     f"<description>{escape(it['desc'])}</description>{enclosure}</item>")
    return ('<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>The Hacker News</title>'
            + "".join(parts) + "</channel></rss>").encode()
