"""FastAPI app: dashboard, settings page and city search."""

import logging
import os
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.birthday_merge import CONFLICT_MESSAGE, Merged, base_json, merge, parse_base
from app.birthdays import (birthdays_form_values, birthdays_lock, birthdays_to_values, load_birthdays,
                           parse_birthdays_form, read_birthdays, save_birthdays)
from app.czech import MONTHS_NOMINATIVE, people_count
from app.departures import DepartureService, DeparturesView, build_departures_view
from app.dpo import DpoClient
from app.forecast_cache import get_forecast
from app.news import NewsClient, NewsService, build_news_view
from app.models import Settings
from app.openmeteo import OpenMeteoClient, OpenMeteoError
from app.settings_store import (load_settings, parse_settings_form, save_settings, stops_form_values,
                                stops_to_values)
from app.view import build_dashboard_view

BASE_DIR = Path(__file__).parent
log = logging.getLogger(__name__)
SEARCH_ERROR = "Hledání teď nefunguje."
_CITY_FIELDS = ("city_name", "city_admin1", "city_country", "city_latitude", "city_longitude", "city_timezone")
MINUTE_STEPS = range(0, 60, 5)
NEWS_WAIT_S = 4.0  # the page never waits longer than this for the news feed
# In the background the feed is refreshed before a visit would find it stale (30 min).
NEWS_REFRESH_S = 5 * 60
NEWS_REFRESH_AGE = timedelta(minutes=20)
DEFAULT_TZ = "Europe/Prague"  # for the birthday page before a city is set


def _to_int(value: str | None) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _today(settings: Settings, now: datetime) -> date:
    """Today's date where the user lives."""
    tz = settings.location.timezone if settings.location else DEFAULT_TZ
    return now.astimezone(ZoneInfo(tz)).date()


def _form_values(settings: Settings) -> dict[str, str]:
    loc = settings.location
    values = dict.fromkeys(_CITY_FIELDS, "")
    if loc:
        values.update(
            city_name=loc.name,
            city_admin1=loc.admin1 or "",
            city_country=loc.country or "",
            city_latitude=str(loc.latitude),
            city_longitude=str(loc.longitude),
            city_timezone=loc.timezone,
        )
    values["watch_hour"] = str(settings.watch_until.hour)
    values["watch_minute"] = str(settings.watch_until.minute)
    values["prob_threshold"] = str(settings.prob_threshold)
    values["mm_threshold"] = f"{settings.mm_threshold:g}".replace(".", ",")
    values["show_news"] = "on" if settings.show_news else ""
    return values


def create_app(
    data_dir: Path,
    client: OpenMeteoClient,
    clock: Callable[[], datetime],
    departures: DepartureService | None = None,
    news_fetch: Callable[[], bytes] | None = None,
) -> FastAPI:
    settings_path = data_dir / "settings.json"
    news = NewsService(data_dir / "news.json", news_fetch) if news_fetch is not None else None

    def keep_news_fresh(stop: threading.Event) -> None:
        while True:
            try:
                if load_settings(settings_path).show_news:
                    news.refresh(clock(), NEWS_REFRESH_AGE).result()
            except Exception:  # keep trying, whatever happened
                log.exception("Background news refresh failed")
            if stop.wait(NEWS_REFRESH_S):
                return

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        stop = threading.Event()
        if news is not None:
            threading.Thread(target=keep_news_fresh, args=(stop,), name="news-refresh", daemon=True).start()
        yield
        stop.set()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
    templates = Jinja2Templates(directory=BASE_DIR / "templates")
    cache_path = data_dir / "forecast.json"
    birthdays_path = data_dir / "birthdays.json"
    background = ThreadPoolExecutor(max_workers=4, thread_name_prefix="page")

    def render_settings(request: Request, values: dict, errors: dict, stops: list[dict], status: int = 200):
        # Hour and minute selects instead of <input type="time">, whose AM/PM display
        # depends on the device language and cannot be forced to 24 h.
        hour, minute = _to_int(values.get("watch_hour")), _to_int(values.get("watch_minute"))
        minutes = set(MINUTE_STEPS)
        if minute is not None and 0 <= minute < 60:
            minutes.add(minute)  # keep an unusual saved minute selectable
        stop_names = {}
        if departures is not None:
            stop_names = {st["code"]: name for st in stops if (name := departures.known_name(st["code"].strip()))}
        return templates.TemplateResponse(
            request, "settings.html",
            {"values": values, "errors": errors, "city_fields": _CITY_FIELDS,
             "hour_selected": hour, "minute_selected": minute, "minutes": sorted(minutes),
             "stops": stops, "stop_names": stop_names,
             "birthday_count": people_count(len(load_birthdays(birthdays_path)))},
            status_code=status,
        )

    def render_birthdays(request: Request, rows: list[dict], errors: dict, base: str, notice: str | None = None,
                         status: int = 200):
        # Always one empty row at the end, so a person can be added even without JavaScript.
        next_key = max((int(r["key"]) for r in rows), default=-1) + 1
        rows = [*rows, {"key": str(next_key), "id": "", "name": "", "day": "", "month": "", "year": ""}]
        return templates.TemplateResponse(
            request, "birthdays.html",
            {"rows": rows, "errors": errors, "months": MONTHS_NOMINATIVE, "base": base, "notice": notice},
            status_code=status,
            # Never from cache: going Back to a saved form would resubmit its old base.
            headers={"Cache-Control": "no-store"},
        )

    def departures_view(settings: Settings, now: datetime) -> DeparturesView | None:
        if departures is None or not settings.stops:
            return None
        boards = departures.boards([stop.code for stop in settings.stops], now)
        return build_departures_view(settings.stops, boards, now)

    @app.get("/", response_class=HTMLResponse)
    def dashboard(request: Request):
        settings = load_settings(settings_path)
        view = deps = None
        articles = ()
        if settings.location is not None:
            now = clock()
            # Departures run alongside the weather so a slow source does not add up.
            pending = background.submit(departures_view, settings, now)
            show_news = settings.show_news and news is not None
            if show_news:
                news.refresh(now)
            result = get_forecast(settings.location, cache_path, client.forecast, now)
            view = build_dashboard_view(settings, result, now, load_birthdays(birthdays_path))
            deps = pending.result()
            if show_news:
                articles = build_news_view(news.articles(now, NEWS_WAIT_S), now)
        return templates.TemplateResponse(request, "dashboard.html",
                                          {"view": view, "departures": deps, "news": articles})

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon():
        return FileResponse(BASE_DIR / "static" / "favicon.ico", media_type="image/x-icon")

    @app.get("/odjezdy", response_class=HTMLResponse)
    def departures_fragment(request: Request):
        deps = departures_view(load_settings(settings_path), clock())
        if deps is None:
            return HTMLResponse("")
        return templates.TemplateResponse(request, "_departures.html", {"departures": deps})

    @app.get("/nastaveni", response_class=HTMLResponse)
    def settings_page(request: Request):
        settings = load_settings(settings_path)
        return render_settings(request, _form_values(settings), {}, stops_to_values(settings.stops))

    @app.post("/nastaveni", response_class=HTMLResponse)
    async def settings_save(request: Request):
        form = {k: v for k, v in (await request.form()).items() if isinstance(v, str)}
        settings, errors = parse_settings_form(form)
        if errors:
            values = {**dict.fromkeys(_CITY_FIELDS, ""), **form}
            return render_settings(request, values, errors, stops_form_values(form), status=400)
        save_settings(settings_path, settings)
        return RedirectResponse("/", status_code=303)

    @app.get("/narozeniny", response_class=HTMLResponse)
    def birthdays_page(request: Request):
        items = load_birthdays(birthdays_path)
        return render_birthdays(request, birthdays_to_values(items), {}, base_json(items))

    @app.post("/narozeniny", response_class=HTMLResponse)
    async def birthdays_save(request: Request):
        form = {k: v for k, v in (await request.form()).items() if isinstance(v, str)}
        items, errors = parse_birthdays_form(form, _today(load_settings(settings_path), clock()))
        if errors:
            # Keep the original base: the merge must still be against what this person first saw.
            return render_birthdays(request, birthdays_form_values(form), errors, form.get("base", ""), status=400)
        with birthdays_lock(birthdays_path):
            base = parse_base(form.get("base"))
            # An unreadable file must not read as "everyone was deleted": merge against what the page showed.
            theirs = read_birthdays(birthdays_path)
            if theirs is None:
                theirs = base or ()
            # Without a base (a page opened before merging existed) the whole list is saved, as before.
            merged = Merged(items, (None,) * len(items)) if base is None else merge(base, items, theirs)
            if not merged.has_conflicts:
                save_birthdays(birthdays_path, merged.items)
        if merged.has_conflicts:
            rows = [{**row, "note": note} for row, note in zip(birthdays_to_values(merged.items), merged.notes)]
            return render_birthdays(request, rows, {}, base_json(theirs), CONFLICT_MESSAGE, status=409)
        return RedirectResponse("/", status_code=303)

    @app.get("/api/mesta")
    def city_search(q: str = ""):
        query = q.strip()
        if len(query) < 2:
            return []
        try:
            return [asdict(loc) for loc in client.search(query)]
        except OpenMeteoError as exc:
            log.warning("City search for %r failed: %s", query, exc)
            return JSONResponse({"error": SEARCH_ERROR}, status_code=503)

    return app


def create_default_app() -> FastAPI:
    """Entry point for `uvicorn app.main:create_default_app --factory`."""
    data_dir = Path(os.environ.get("POCASI_DATA_DIR", "data"))
    http = httpx.Client(headers={"User-Agent": "ranni-pocasi"})
    departures = DepartureService(DpoClient(http).stop)
    news = NewsClient(http)
    return create_app(data_dir, OpenMeteoClient(http), lambda: datetime.now(timezone.utc), departures, news.fetch)
