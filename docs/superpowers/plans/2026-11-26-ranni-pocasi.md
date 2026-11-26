# Ranní počasí: plán implementace

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Cíl:** Ranní stránka s předpovědí na den a jasným verdiktem „vezmi si deštník“ pro jedno nastavené město, provozovaná v Debian LXC na Proxmoxu.

**Architektura:** FastAPI aplikace, HTML skládá server (Jinja2), JavaScript jen pro vyhledání města v nastavení. Čistá logika (verdikt, parsování, texty) je oddělená od HTTP a souborů, aby šla testovat bez sítě. Nastavení a poslední předpověď leží jako JSON soubory v datovém adresáři.

**Technologie:** Python 3.11+, FastAPI, Jinja2, httpx, uvicorn, python-multipart, pytest. Open-Meteo Forecast + Geocoding API. Písmo Geist a ikony Phosphor hostované lokálně.

**Spec:** [docs/superpowers/specs/2026-11-26-ranni-pocasi-design.md](../specs/2026-11-26-ranni-pocasi-design.md), vizuální předloha [2026-11-26-ranni-pocasi-mockup.html](../specs/2026-11-26-ranni-pocasi-mockup.html).

## Globální omezení

- Python >= 3.11 (cílový Debian 13 má 3.13).
- Běhové závislosti jen: `fastapi`, `uvicorn`, `jinja2`, `httpx`, `python-multipart`. Vývojové: `pytest`. Žádný frontendový build, žádné CDN za běhu.
- UI česky. Texty verdiktu přesně podle tabulky ve specu (viz Task 7). V žádném viditelném textu znaky `—` ani `–`.
- Akcent jen `#2b56cc` (světlý) / `#7393ff` (tmavý), klidné stavy šedé, varovná barva jen pro chybový stav. Světlý/tmavý režim podle `prefers-color-scheme`.
- Open-Meteo bez API klíče, `timezone=auto`, `forecast_days=2`.
- Výchozí hodnoty: Hlídat do `17:00`, hranice `50 %`, `0,3 mm`. Zítřejší okno začíná `06:00`. Cache předpovědi platí 15 minut. Poznámka o starých datech od stáří 1 hodiny.
- Všechny časy v časové zóně vybraného místa.
- Datový adresář z proměnné prostředí `POCASI_DATA_DIR` (výchozí `./data`).
- Aplikace v kořeni `/home/kuba/web_dashboard`. Složka `ES-D-P-O-` se nemění, je v `.gitignore` a nenahrává se při nasazení.
- Commit zprávy bez řádku `Co-Authored-By` (pravidlo uživatele).

## Na co se zaměřit při review

Vstupy, které spec naznačuje, ale snadno se přehlédnou. Ke každému je test v uvedeném tasku.

1. Po změně města se nesmí ukázat předpověď starého města, ani když stažení nové selže (Task 5, `test_cache_for_other_location_is_never_used`).
2. Pole s mm přijme desetinnou čárku `0,3` (Task 6, `test_mm_accepts_decimal_comma`).
3. Open-Meteo občas vrátí `null` (typicky `precipitation_probability`), aplikace nesmí spadnout a bere to jako 0 (Task 3, `test_null_values_become_zero`).
4. Poškozený nebo chybějící `settings.json` / `forecast.json` vede k výchozímu nastavení / žádné cache, ne k chybě 500 (Task 5 a 6).
5. Otevření stránky přesně v čas „Hlídat do“ nebo s „Hlídat do“ před 6:00 nesmí spadnout a vyhodnotí zítřek (Task 4, `test_exactly_at_watch_until_switches_to_tomorrow`, `test_watch_until_before_six`).

## Struktura souborů

```
.gitignore
pyproject.toml               # jen konfigurace pytestu
requirements.txt             # běhové závislosti
requirements-dev.txt         # -r requirements.txt + pytest
README.md                    # spuštění lokálně, založení CT, nasazení
app/
  __init__.py
  czech.py                   # české datumy a časy
  weather_codes.py           # WMO kód -> popis, ikona, sníh
  models.py                  # dataclassy Location, Settings, HourForecast, DayForecast, CurrentWeather, Forecast
  openmeteo.py               # parse_forecast, OpenMeteoClient, OpenMeteoError
  verdict.py                 # čistá logika verdiktu
  forecast_cache.py          # cache předpovědi na disku, ForecastResult
  settings_store.py          # načtení/uložení nastavení, validace formuláře
  view.py                    # DashboardView a texty verdiktu
  main.py                    # FastAPI, routy, create_app
  templates/base.html, dashboard.html, settings.html
  static/css/app.css, static/js/settings.js, static/vendor/...
tests/
  factories.py               # raw_forecast() ve tvaru odpovědi Open-Meteo
  test_*.py
deploy/
  deploy.sh                  # spouští se na vývojovém počítači
  remote-setup.sh            # běží v CT, idempotentní
  ranni-pocasi.service
```

---

### Task 1: Repozitář a české datumy

**Files:**
- Create: `.gitignore`, `pyproject.toml`, `requirements.txt`, `requirements-dev.txt`, `app/__init__.py`, `app/czech.py`
- Test: `tests/test_czech.py`

**Interfaces:**
- Produces: `format_date_long(d: date) -> str`, `format_date_short(d: date) -> str`, `format_time(t: time | datetime) -> str`

- [ ] **Step 1: Založit repozitář**

```bash
cd /home/kuba/web_dashboard && git init -b main
```

`.gitignore`: `.venv/`, `__pycache__/`, `.pytest_cache/`, `data/`, `.superpowers/`, `ES-D-P-O-/`.
`pyproject.toml`: jen `[tool.pytest.ini_options]` s `pythonpath = ["."]` a `testpaths = ["tests"]`.
`requirements.txt`: `fastapi>=0.115`, `uvicorn>=0.32`, `jinja2>=3.1`, `httpx>=0.28`, `python-multipart>=0.0.20`. `requirements-dev.txt`: `-r requirements.txt`, `pytest>=8`.

```bash
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
```

- [ ] **Step 2: Napsat padající testy**

```python
from datetime import date, time, datetime
from app.czech import format_date_long, format_date_short, format_time

def test_long_date():
    assert format_date_long(date(2026, 11, 26)) == "čtvrtek 26. listopadu"
    assert format_date_long(date(2026, 3, 1)) == "neděle 1. března"

def test_short_date():
    assert format_date_short(date(2026, 11, 27)) == "pátek 27. 11."

def test_time_has_no_leading_zero_hour():
    assert format_time(time(9, 0)) == "9:00"
    assert format_time(time(17, 0)) == "17:00"
    assert format_time(datetime(2026, 11, 26, 5, 30)) == "5:30"
```

- [ ] **Step 3: Ověřit, že testy padají**

Run: `.venv/bin/pytest tests/test_czech.py -v`
Expected: FAIL (`ModuleNotFoundError: app.czech`)

- [ ] **Step 4: Implementovat `app/czech.py`**

Vlastní seznamy dnů (pondělí..neděle) a měsíců v 2. pádě (ledna..prosince), žádná závislost na systémovém locale.

- [ ] **Step 5: Ověřit, že testy projdou**

Run: `.venv/bin/pytest tests/test_czech.py -v`
Expected: PASS

- [ ] **Step 6: Commit (včetně specu a předlohy)**

```bash
git add .gitignore pyproject.toml requirements*.txt app tests docs
git commit -m "chore: init project, add Czech date formatting and design docs"
```

---

### Task 2: WMO kódy počasí

**Files:**
- Create: `app/weather_codes.py`
- Test: `tests/test_weather_codes.py`

**Interfaces:**
- Produces: `describe(code: int) -> tuple[str, str]` (český popis, CSS třída ikony Phosphor bez prefixu `ph`, např. `"ph-cloud"`), `is_snow(code: int) -> bool`

- [ ] **Step 1: Napsat padající testy**

```python
from app.weather_codes import describe, is_snow

def test_known_codes():
    assert describe(0) == ("Jasno", "ph-sun")
    assert describe(3) == ("Zataženo", "ph-cloud")
    assert describe(61)[1] == "ph-cloud-rain"
    assert describe(73)[1] == "ph-cloud-snow"
    assert describe(95)[1] == "ph-cloud-lightning"

def test_unknown_code_has_fallback():
    assert describe(1234) == ("Neznámý stav", "ph-cloud")

def test_snow_codes():
    assert all(is_snow(c) for c in (71, 73, 75, 77, 85, 86))
    assert not any(is_snow(c) for c in (0, 3, 61, 80, 95))
```

- [ ] **Step 2: Ověřit pád** `.venv/bin/pytest tests/test_weather_codes.py -v` → FAIL

- [ ] **Step 3: Implementovat tabulku pro všechny WMO kódy Open-Meteo** (0, 1, 2, 3, 45, 48, 51–57, 61–67, 71–77, 80–82, 85, 86, 95, 96, 99). Ikony: `ph-sun`, `ph-cloud-sun`, `ph-cloud`, `ph-cloud-fog`, `ph-cloud-rain`, `ph-cloud-snow`, `ph-cloud-lightning`.

- [ ] **Step 4: Ověřit průchod** → PASS

- [ ] **Step 5: Commit** `git commit -m "feat: map WMO weather codes to Czech descriptions and icons"`

---

### Task 3: Modely a klient Open-Meteo

**Files:**
- Create: `app/models.py`, `app/openmeteo.py`, `tests/factories.py`
- Test: `tests/test_openmeteo.py`

**Interfaces:**
- Produces (`app/models.py`, všechny `@dataclass(frozen=True)`):
  - `Location(name: str, admin1: str | None, country: str | None, latitude: float, longitude: float, timezone: str)`
  - `Settings(location: Location | None = None, watch_until: time = time(17, 0), prob_threshold: int = 50, mm_threshold: float = 0.3)`
  - `HourForecast(time: datetime, temperature: float, precip_probability: int, precipitation: float, snowfall: float, weather_code: int)` (time je aware v zóně místa)
  - `DayForecast(date: date, temp_max: float, temp_min: float, sunrise: datetime, sunset: datetime)`
  - `CurrentWeather(time: datetime, temperature: float, apparent_temperature: float, weather_code: int, wind_speed: float)`
  - `Forecast(timezone: str, current: CurrentWeather, hours: tuple[HourForecast, ...], days: tuple[DayForecast, ...])`
- Produces (`app/openmeteo.py`):
  - `class OpenMeteoError(Exception)`
  - `parse_forecast(raw: dict) -> Forecast` (vyhodí `OpenMeteoError` při chybějících klíčích)
  - `class OpenMeteoClient: __init__(self, http: httpx.Client)`, `forecast(self, location: Location) -> dict` (surový JSON), `search(self, query: str) -> list[Location]`
- Produces (`tests/factories.py`): `raw_forecast(day=date(2026, 11, 26), probs=None, precip=None, codes=None, snow=None, tz="Europe/Prague", current_time="06:45") -> dict` (klíče slovníků = posun hodiny od půlnoci `day`, 0..47), konstanty `RAIN_PROBS`, `RAIN_PRECIP`, `RAIN_CODES`, `PRAHA: Location`.

- [ ] **Step 1: Napsat `tests/factories.py`**

`raw_forecast` vrací slovník ve tvaru odpovědi `GET https://api.open-meteo.com/v1/forecast`: `timezone`, `current` (`time`, `temperature_2m`=2.0, `apparent_temperature`=-1.0, `weather_code`=3, `wind_speed_10m`=14.0), `hourly` (48 hodin od půlnoci `day`: `time` ve tvaru `"2026-11-26T14:00"`, `temperature_2m`=3.0, `precipitation_probability`, `precipitation`, `snowfall`, `weather_code`, výchozí 0/0.0/0.0/3), `daily` (2 dny: `time`, `temperature_2m_max`=6.0, `temperature_2m_min`=1.0, `sunrise` `"…T07:29"`, `sunset` `"…T16:04"`).

Scénář z předlohy:

```python
RAIN_PROBS = {6: 10, 7: 10, 8: 15, 9: 20, 10: 25, 11: 30, 12: 40, 13: 45, 14: 70,
              15: 75, 16: 65, 17: 50, 18: 35, 19: 25, 20: 20, 21: 15, 22: 10}
RAIN_PRECIP = {14: 0.8, 15: 1.2, 16: 0.9, 17: 0.4}
RAIN_CODES = {13: 61, 14: 61, 15: 61, 16: 61, 17: 61}
PRAHA = Location("Praha", "Hlavní město Praha", "Česko", 50.088, 14.4208, "Europe/Prague")
```

- [ ] **Step 2: Napsat padající testy**

```python
def test_parse_forecast_builds_aware_hours():
    f = parse_forecast(raw_forecast(probs=RAIN_PROBS))
    assert len(f.hours) == 48
    h = f.hours[15]
    assert h.time == datetime(2026, 11, 26, 15, tzinfo=ZoneInfo("Europe/Prague"))
    assert h.precip_probability == 75
    assert f.days[0].sunrise.hour == 7 and f.days[0].sunrise.minute == 29
    assert f.current.wind_speed == 14.0

def test_null_values_become_zero():
    raw = raw_forecast()
    raw["hourly"]["precipitation_probability"][10] = None
    raw["hourly"]["precipitation"][10] = None
    h = parse_forecast(raw).hours[10]
    assert h.precip_probability == 0 and h.precipitation == 0.0

def test_parse_rejects_broken_payload():
    with pytest.raises(OpenMeteoError):
        parse_forecast({"hourly": {}})

def test_forecast_request_params():
    seen = {}
    def handler(request):
        seen.update(request.url.params)
        return httpx.Response(200, json=raw_forecast())
    client = OpenMeteoClient(httpx.Client(transport=httpx.MockTransport(handler)))
    client.forecast(PRAHA)
    assert seen["timezone"] == "auto" and seen["forecast_days"] == "2"
    assert "precipitation_probability" in seen["hourly"]

def test_forecast_http_error_raises():
    client = OpenMeteoClient(httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503))))
    with pytest.raises(OpenMeteoError):
        client.forecast(PRAHA)

def test_search_maps_results():
    payload = {"results": [{"name": "Praha", "admin1": "Hlavní město Praha", "country": "Česko",
                            "latitude": 50.088, "longitude": 14.4208, "timezone": "Europe/Prague"}]}
    client = OpenMeteoClient(httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=payload))))
    assert client.search("Prah") == [PRAHA]

def test_search_without_results_key_is_empty():
    client = OpenMeteoClient(httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={}))))
    assert client.search("xyzxyz") == []
```

- [ ] **Step 3: Ověřit pád** `.venv/bin/pytest tests/test_openmeteo.py -v` → FAIL

- [ ] **Step 4: Implementovat `app/models.py` a `app/openmeteo.py`**

Forecast: `GET https://api.open-meteo.com/v1/forecast` s `latitude`, `longitude`, `current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m`, `hourly=temperature_2m,precipitation_probability,precipitation,snowfall,weather_code`, `daily=temperature_2m_max,temperature_2m_min,sunrise,sunset`, `timezone=auto`, `forecast_days=2`. Geocoding: `GET https://geocoding-api.open-meteo.com/v1/search` s `name`, `count=5`, `language=cs`, `format=json`. Timeout 5 s. Každá `httpx.HTTPError`, status mimo 2xx nebo nevalidní JSON → `OpenMeteoError`. Časy z API jsou lokální bez offsetu: `datetime.fromisoformat(s).replace(tzinfo=ZoneInfo(raw["timezone"]))`.

- [ ] **Step 5: Ověřit průchod** → PASS

- [ ] **Step 6: Commit** `git commit -m "feat: add data models and Open-Meteo client"`

---

### Task 4: Logika verdiktu

**Files:**
- Create: `app/verdict.py`
- Test: `tests/test_verdict.py`

**Interfaces:**
- Consumes: `Forecast`, `Settings`, `is_snow`, `tests/factories.raw_forecast`
- Produces:
  - `class Kind(StrEnum): RAIN="rain", SNOW="snow", MIXED="mixed", CLEAR="clear", NO_DATA="no_data"`
  - `@dataclass(frozen=True) Verdict(kind: Kind, day: date, is_tomorrow: bool, window_start: datetime, window_end: datetime, start: datetime | None, max_probability: int | None, max_probability_at: datetime | None, triggering: frozenset[datetime])`
  - `evaluate(forecast: Forecast, settings: Settings, now: datetime) -> Verdict` (`now` aware, libovolná zóna)

- [ ] **Step 1: Napsat padající testy**

Pomocníci v testu: `TZ = ZoneInfo("Europe/Prague")`, `at(h, m=0, day=26) -> datetime` v TZ, `fc(**kw) = parse_forecast(raw_forecast(**kw))`, `S = Settings(location=PRAHA)`.

```python
def test_rain_in_window():
    v = evaluate(fc(probs=RAIN_PROBS, precip=RAIN_PRECIP, codes=RAIN_CODES), S, at(6, 45))
    assert v.kind == Kind.RAIN and not v.is_tomorrow
    assert v.window_start == at(6) and v.window_end == at(17)
    assert v.start == at(14)
    assert (v.max_probability, v.max_probability_at) == (75, at(15))
    assert v.triggering == {at(14), at(15), at(16), at(17)}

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
    assert evaluate(fc(probs={5: 90, 18: 90}), S, at(6, 45)).kind == Kind.CLEAR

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
    assert v.window_start == at(5, day=27) == v.window_end

def test_no_data_when_forecast_does_not_cover_window():
    v = evaluate(fc(day=date(2026, 11, 24)), S, at(6, 45))
    assert v.kind == Kind.NO_DATA and v.triggering == frozenset()

def test_now_in_utc_is_converted():
    v = evaluate(fc(probs=RAIN_PROBS), S, at(6, 45).astimezone(timezone.utc))
    assert v.window_start == at(6)
```

- [ ] **Step 2: Ověřit pád** `.venv/bin/pytest tests/test_verdict.py -v` → FAIL

- [ ] **Step 3: Implementovat `evaluate`**

Okno:

```python
tz = ZoneInfo(forecast.timezone)
local_now = now.astimezone(tz)
if local_now < datetime.combine(local_now.date(), settings.watch_until, tz):
    day, is_tomorrow = local_now.date(), False
    start = local_now.replace(minute=0, second=0, microsecond=0)
else:
    day, is_tomorrow = local_now.date() + timedelta(days=1), True
    start = datetime.combine(day, min(time(6), settings.watch_until), tz)
end = datetime.combine(day, settings.watch_until, tz)
```

Hodiny okna: `start <= h.time <= end`. Pokrytí: v datech musí být hodina `start` i hodina `end` zaokrouhlená dolů na celou hodinu, jinak `NO_DATA`. Spouštěcí hodina: `precip_probability >= prob_threshold or precipitation >= mm_threshold`. Sněhová hodina: `snowfall > 0 or is_snow(weather_code)`. Jen sněhové → `SNOW`, jen ostatní → `RAIN`, obojí → `MIXED`, žádná spouštěcí → `CLEAR`. Maximum pravděpodobnosti přes celé okno, při shodě první hodina.

- [ ] **Step 4: Ověřit průchod** → PASS

- [ ] **Step 5: Commit** `git commit -m "feat: evaluate umbrella verdict for the watched window"`

---

### Task 5: Cache předpovědi

**Files:**
- Create: `app/forecast_cache.py`
- Test: `tests/test_forecast_cache.py`

**Interfaces:**
- Consumes: `Location`, `Forecast`, `parse_forecast`, `OpenMeteoError`
- Produces:
  - `@dataclass(frozen=True) ForecastResult(forecast: Forecast | None, fetched_at: datetime | None, last_fetch_failed: bool)` (`fetched_at` aware UTC)
  - `get_forecast(location: Location, cache_path: Path, fetch: Callable[[Location], dict], now: datetime, max_age: timedelta = timedelta(minutes=15)) -> ForecastResult`

Formát souboru: `{"latitude": …, "longitude": …, "fetched_at": "ISO UTC", "last_fetch_failed": bool, "raw": {…}}`.

- [ ] **Step 1: Napsat padající testy**

`now = datetime(2026, 11, 26, 5, 45, tzinfo=timezone.utc)`, `fetch_ok` vrací `raw_forecast()` a počítá volání, `fetch_fail` vyhodí `OpenMeteoError`.

```python
def test_fresh_cache_skips_fetch(tmp_path): ...
    # první volání s fetch_ok uloží, druhé o 10 min později nevolá fetch, last_fetch_failed False
def test_stale_cache_refetches(tmp_path): ...
    # o 16 min později fetch zavolán, fetched_at == nový now
def test_failed_fetch_falls_back_to_cache(tmp_path): ...
    # uloženo v 5:45, o 2 h fetch_fail -> forecast není None, fetched_at == 5:45, last_fetch_failed True
def test_failed_fetch_without_cache(tmp_path): ...
    # forecast None, fetched_at None, last_fetch_failed True
def test_cache_for_other_location_is_never_used(tmp_path): ...
    # uloženo pro PRAHA, pak BRNO (jiné souřadnice) s fetch_fail -> forecast None
    # a s fetch_ok -> fetch zavolán i přes čerstvou cache
def test_corrupted_cache_file_is_ignored(tmp_path): ...
    # do souboru "{nonsense" -> chová se jako bez cache, žádná výjimka
```

Každý test má konkrétní `assert` na `forecast is None`, `fetched_at`, `last_fetch_failed` a počet volání `fetch` podle komentáře.

- [ ] **Step 2: Ověřit pád** → FAIL

- [ ] **Step 3: Implementovat `get_forecast`.** Cache je platná pro místo, pokud souřadnice souhlasí (`round(…, 4)`). Zápis atomicky (`tmp` soubor + `os.replace`), adresář vytvořit, pokud chybí. Po selhání se do souboru zapíše `last_fetch_failed: true`, data zůstanou.

- [ ] **Step 4: Ověřit průchod** → PASS

- [ ] **Step 5: Commit** `git commit -m "feat: cache last forecast on disk with fallback on fetch failure"`

---

### Task 6: Uložení nastavení a validace formuláře

**Files:**
- Create: `app/settings_store.py`
- Test: `tests/test_settings_store.py`

**Interfaces:**
- Consumes: `Settings`, `Location`
- Produces:
  - `load_settings(path: Path) -> Settings` (chybějící nebo poškozený soubor → `Settings()`)
  - `save_settings(path: Path, settings: Settings) -> None` (atomicky)
  - `parse_settings_form(form: Mapping[str, str]) -> tuple[Settings | None, dict[str, str]]` (při chybě `None` a slovník chyb podle pole)
- Pole formuláře: `city_name`, `city_admin1`, `city_country`, `city_latitude`, `city_longitude`, `city_timezone`, `watch_until`, `prob_threshold`, `mm_threshold`. Klíče chyb: `city`, `watch_until`, `prob_threshold`, `mm_threshold`.

- [ ] **Step 1: Napsat padající testy**

```python
VALID = {"city_name": "Praha", "city_admin1": "Hlavní město Praha", "city_country": "Česko",
         "city_latitude": "50.088", "city_longitude": "14.4208", "city_timezone": "Europe/Prague",
         "watch_until": "17:00", "prob_threshold": "50", "mm_threshold": "0.3"}

def test_roundtrip(tmp_path):
    s = Settings(location=PRAHA, watch_until=time(16, 30), prob_threshold=40, mm_threshold=0.5)
    save_settings(tmp_path / "s.json", s)
    assert load_settings(tmp_path / "s.json") == s

def test_missing_and_corrupted_file_give_defaults(tmp_path):
    assert load_settings(tmp_path / "none.json") == Settings()
    (tmp_path / "bad.json").write_text("{oops")
    assert load_settings(tmp_path / "bad.json") == Settings()

def test_valid_form():
    s, errors = parse_settings_form(VALID)
    assert errors == {} and s == Settings(location=PRAHA)

def test_mm_accepts_decimal_comma():
    s, _ = parse_settings_form({**VALID, "mm_threshold": "0,3"})
    assert s.mm_threshold == 0.3

def test_city_must_come_from_search():
    _, errors = parse_settings_form({**VALID, "city_latitude": ""})
    assert errors["city"] == "Vyber město ze seznamu."
    _, errors = parse_settings_form({**VALID, "city_timezone": "Mars/Base"})
    assert errors["city"] == "Vyber město ze seznamu."

def test_invalid_time():
    for bad in ("25:00", "abc", ""):
        _, errors = parse_settings_form({**VALID, "watch_until": bad})
        assert errors["watch_until"] == "Zadej čas ve tvaru HH:MM."

def test_threshold_ranges():
    _, e = parse_settings_form({**VALID, "prob_threshold": "101"})
    assert e["prob_threshold"] == "Zadej číslo od 0 do 100."
    _, e = parse_settings_form({**VALID, "mm_threshold": "0"})
    assert e["mm_threshold"] == "Zadej číslo od 0,1 do 10."
```

- [ ] **Step 2: Ověřit pád** → FAIL
- [ ] **Step 3: Implementovat.** Časová zóna se ověří přes `ZoneInfo` (chyba → chyba `city`). `watch_until` regex `^\d{1,2}:\d{2}$` + platný `time`. JSON: `watch_until` jako `"HH:MM"`, `location` jako objekt nebo `null`.
- [ ] **Step 4: Ověřit průchod** → PASS
- [ ] **Step 5: Commit** `git commit -m "feat: persist settings and validate settings form"`

---

### Task 7: Model stránky a texty verdiktu

**Files:**
- Create: `app/view.py`
- Test: `tests/test_view.py`

**Interfaces:**
- Consumes: `evaluate`, `Verdict`, `Kind`, `ForecastResult`, `Settings`, `describe`, `format_date_long`, `format_date_short`, `format_time`
- Produces:
  - `@dataclass(frozen=True) HourTile(label: str, icon: str, temp: str, prob: str, state: str, is_end: bool)` (`state` je `""`, `"wet"` nebo `"out"`)
  - `@dataclass(frozen=True) DashboardView(city: str, date_label: str, day_tag: str | None, kind: str, icon: str, headline: str, sentence: Markup, stale_note: str | None, now_temp: str | None, now_desc: str | None, now_icon: str | None, feels_like: str | None, wind: str | None, max_min: str | None, sunrise: str | None, sunset: str | None, hours: tuple[HourTile, ...], watch_label: str)`
  - `build_dashboard_view(settings: Settings, result: ForecastResult, now: datetime) -> DashboardView` (volá se jen s nastaveným městem)

Texty (přesně):

| kind | headline | sentence (dnes) | sentence (zítra) |
|---|---|---|---|
| rain | `Vezmi si deštník.` | `Od <b>{start}</b> prší, nejvíc <b>{p} %</b> v {pt}. Hlídám do {w}.` | `Zítra od <b>{start}</b> prší, …` (zbytek stejný) |
| snow | `Vezmi si deštník.` | `Od <b>{start}</b> sněží, …` | `Zítra od <b>{start}</b> sněží, …` |
| mixed | `Vezmi si deštník.` | `Od <b>{start}</b> prší a sněží, …` | `Zítra od <b>{start}</b> prší a sněží, …` |
| clear | `Deštník nech doma.` | `Do {w} nejvýš <b>{p} %</b> šance na srážky.` | `Zítra do {w} nejvýš <b>{p} %</b> šance na srážky.` |
| no_data | `Nemám předpověď.` | `Open-Meteo teď neodpovídá. Zkus stránku obnovit za chvíli.` | stejné |

Všechna pole `icon` ve view jsou celé CSS třídy (`"ph ph-cloud"`, tj. `"ph " + describe(code)[1]`). Ikona verdiktu: rain/mixed `ph-fill ph-umbrella`, snow `ph ph-snowflake`, clear ikona aktuálního stavu, no_data `ph ph-cloud-slash`. Poznámka: `Předpověď z {čas}, novější se nepodařilo stáhnout.`, jen když `last_fetch_failed` a `fetched_at` je starší než 1 hodina (čas v zóně místa). Štítek zítřka: `Zítra, {format_date_short}`. `max_min`: `max 6°, min 1°`, zítra `zítra max 6°, min 1°`. Teploty zaokrouhlené na celé stupně (`"-1°"`), vítr `"14 km/h"`, pravděpodobnost `"10 %"`. Hodiny: dnes od aktuální hodiny do 23:00, zítra 6:00–23:00; `wet` = spouštěcí hodina, `out` = po konci okna, `is_end` = hodina konce okna. Při `no_data` nebo `forecast is None` jsou všechna pole o počasí `None` a `hours` prázdné. `watch_label`: `do 17:00`.

- [ ] **Step 1: Napsat padající testy**

Pomocník `view_for(now, failed=False, fetched_at=None, **forecast_kw)` sestaví `ForecastResult` z `raw_forecast` a zavolá `build_dashboard_view(Settings(location=PRAHA), …)`.

```python
def test_rain_view():
    v = view_for(at(6, 45), probs=RAIN_PROBS, precip=RAIN_PRECIP, codes=RAIN_CODES)
    assert v.headline == "Vezmi si deštník."
    assert str(v.sentence) == "Od <b>14:00</b> prší, nejvíc <b>75 %</b> v 15:00. Hlídám do 17:00."
    assert v.date_label == "čtvrtek 26. listopadu" and v.day_tag is None
    assert v.hours[0].label == "6" and v.hours[-1].label == "23"
    assert [t.label for t in v.hours if t.state == "wet"] == ["14", "15", "16", "17"]
    assert [t.label for t in v.hours if t.is_end] == ["17"]
    assert v.hours[12].state == "out"          # 18:00
    assert v.max_min == "max 6°, min 1°" and v.feels_like == "-1°" and v.wind == "14 km/h"

def test_snow_and_mixed_sentences():
    snow = view_for(at(6, 45), probs={9: 60, 11: 60}, codes={9: 73, 11: 73})
    assert str(snow.sentence) == "Od <b>9:00</b> sněží, nejvíc <b>60 %</b> v 9:00. Hlídám do 17:00."
    mixed = view_for(at(6, 45), probs={9: 60, 14: 70}, codes={9: 73, 14: 61})
    assert str(mixed.sentence).startswith("Od <b>9:00</b> prší a sněží,")

def test_clear_view():
    v = view_for(at(6, 45), probs={8: 15})
    assert v.headline == "Deštník nech doma."
    assert str(v.sentence) == "Do 17:00 nejvýš <b>15 %</b> šance na srážky."

def test_tomorrow_view():
    v = view_for(at(20, 10), probs={24 + 9: 20})
    assert v.day_tag == "Zítra, pátek 27. 11."
    assert str(v.sentence) == "Zítra do 17:00 nejvýš <b>20 %</b> šance na srážky."
    assert v.max_min.startswith("zítra max")
    assert v.hours[0].label == "6" and v.date_label == "čtvrtek 26. listopadu"

def test_stale_note_only_after_one_hour():
    old = view_for(at(6, 45), failed=True, fetched_at=at(5, 30))
    assert old.stale_note == "Předpověď z 5:30, novější se nepodařilo stáhnout."
    assert view_for(at(6, 45), failed=True, fetched_at=at(6, 20)).stale_note is None

def test_no_data_view():
    v = build_dashboard_view(Settings(location=PRAHA), ForecastResult(None, None, True), at(6, 45))
    assert v.headline == "Nemám předpověď."
    assert str(v.sentence) == "Open-Meteo teď neodpovídá. Zkus stránku obnovit za chvíli."
    assert v.hours == () and v.now_temp is None
```

- [ ] **Step 2: Ověřit pád** → FAIL
- [ ] **Step 3: Implementovat `build_dashboard_view`.** `sentence` sestavit jako `Markup` (čísla a časy, žádný uživatelský vstup).
- [ ] **Step 4: Ověřit průchod** → PASS
- [ ] **Step 5: Commit** `git commit -m "feat: build dashboard view model and verdict copy"`

---

### Task 8: Webová aplikace, šablony a vzhled

**Files:**
- Create: `app/main.py`, `app/templates/base.html`, `app/templates/dashboard.html`, `app/templates/settings.html`, `app/static/css/app.css`, `app/static/js/settings.js`, `app/static/vendor/…`
- Test: `tests/test_app.py`

**Interfaces:**
- Consumes: vše z Tasků 3–7
- Produces: `create_app(data_dir: Path, client: OpenMeteoClient, clock: Callable[[], datetime]) -> FastAPI`, `create_default_app() -> FastAPI` (čte `POCASI_DATA_DIR`, `clock = lambda: datetime.now(timezone.utc)`, pro `uvicorn --factory`)
- Routy: `GET /` dashboard, `GET /nastaveni` formulář, `POST /nastaveni` (úspěch → `303` na `/`, chyba → `400` s formulářem a chybami), `GET /api/mesta?q=` JSON seznam míst (pod 2 znaky `[]` bez volání API, chyba API → `503` a `{"error": "Hledání teď nefunguje."}`), `/static` soubory.

- [ ] **Step 1: Napsat padající testy**

`FakeClient` s `forecast()` vracejícím `raw_forecast(probs=RAIN_PROBS, precip=RAIN_PRECIP, codes=RAIN_CODES)` (nebo vyhazujícím `OpenMeteoError`) a `search()` vracejícím `[PRAHA]`. `clock` vrací `at(6, 45)`. `TestClient(create_app(tmp_path, fake, clock))`.

```python
def test_empty_state_without_city(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Nejdřív nastav město." in r.text and 'href="/nastaveni"' in r.text

def test_dashboard_shows_verdict(client_with_praha):
    r = client_with_praha.get("/")
    assert "Vezmi si deštník." in r.text and "Praha" in r.text and "čtvrtek 26. listopadu" in r.text

def test_dashboard_survives_api_outage_without_cache(client_with_praha_failing):
    r = client_with_praha_failing.get("/")
    assert r.status_code == 200 and "Nemám předpověď." in r.text

def test_settings_form_prefilled(client_with_praha):
    r = client_with_praha.get("/nastaveni")
    assert 'value="17:00"' in r.text and 'value="Praha"' in r.text

def test_settings_post_saves_and_redirects(client, tmp_path):
    r = client.post("/nastaveni", data={**VALID, "mm_threshold": "0,4"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"
    assert load_settings(tmp_path / "settings.json").mm_threshold == 0.4

def test_settings_post_shows_errors(client):
    r = client.post("/nastaveni", data={**VALID, "watch_until": "99:99"})
    assert r.status_code == 400 and "Zadej čas ve tvaru HH:MM." in r.text

def test_city_search(client):
    assert client.get("/api/mesta?q=P").json() == []
    assert client.get("/api/mesta?q=Prah").json()[0]["name"] == "Praha"

def test_no_dashes_in_pages(client_with_praha):
    for path in ("/", "/nastaveni"):
        text = client_with_praha.get(path).text
        assert "—" not in text and "–" not in text
```

`VALID` importovat z `tests/test_settings_store.py` nebo přesunout do `tests/factories.py`. Soubory v datovém adresáři: `settings.json`, `forecast.json`.

- [ ] **Step 2: Ověřit pád** `.venv/bin/pytest tests/test_app.py -v` → FAIL

- [ ] **Step 3: Implementovat `app/main.py` a šablony**

`/` bez města vykreslí prázdný stav: nadpis `Nejdřív nastav město.` a tlačítko `Otevřít nastavení` (odkaz na `/nastaveni`). Jinak `get_forecast(…, fetch=client.forecast, now=clock())` → `build_dashboard_view` → `dashboard.html`. Struktura a třídy podle předlohy (varianta A): hlavička, verdikt (+ `stale_note` malým písmem pod větou, + `day_tag` nad verdiktem), blok „teď“, „Po hodinách“ s `watch_label`, detaily 2×2. Při `kind == "no_data"` se vykreslí jen hlavička a verdikt, ikona ve varovné barvě. Při `kind == "clear"` je ikona šedá, jinak akcentní. `settings.html` podle předlohy: popisky nad poli, chyby pod poli, viditelné pole města + skrytá pole `city_*`, `Hlídat do` jako `<input type="time">` s nápovědou `Obvykle čas, kdy jdeš z práce domů.`, `Deštník od šance na srážky` jako `<input type="range" min="0" max="100" step="5">` s výstupem `%`, `Deštník od množství srážek` jako `<input inputmode="decimal">` s jednotkou `mm za hodinu` a nápovědou `Stačí jedna hodina nad kteroukoli z obou hranic.`, tlačítko `Uložit`, šipka zpět na `/`. `<html lang="cs">`, `<meta name="viewport" content="width=device-width, initial-scale=1">`.

- [ ] **Step 4: Ověřit průchod** → PASS

- [ ] **Step 5: Stáhnout písmo a ikony do `app/static/vendor/`**

```bash
V=app/static/vendor; mkdir -p $V/geist $V/phosphor/regular $V/phosphor/fill
curl -fL -o $V/geist/Geist-Variable.woff2 https://cdn.jsdelivr.net/npm/geist@1.3.1/dist/fonts/geist-sans/Geist-Variable.woff2
for w in regular fill; do
  curl -fL -o $V/phosphor/$w/style.css https://unpkg.com/@phosphor-icons/web@2.1.1/src/$w/style.css
done
curl -fL -o $V/phosphor/regular/Phosphor.woff2 https://unpkg.com/@phosphor-icons/web@2.1.1/src/regular/Phosphor.woff2
curl -fL -o $V/phosphor/fill/Phosphor-Fill.woff2 https://unpkg.com/@phosphor-icons/web@2.1.1/src/fill/Phosphor-Fill.woff2
file $V/geist/*.woff2 $V/phosphor/*/*.woff2
```

Expected: všechny `.woff2` jsou `Web Open Font Format (Version 2)`. Pokud cesta ke Geist neexistuje, najít soubor ve výpisu `https://cdn.jsdelivr.net/npm/geist@1.3.1/` (font musí pokrývat českou diakritiku).

- [ ] **Step 6: Napsat `app/static/css/app.css` a `app/static/js/settings.js`**

CSS: barevné tokeny, rozměry a zaoblení přeneseny z předlohy (`.wx` → `:root`, tmavý režim přes `@media (prefers-color-scheme: dark)`), `@font-face` pro Geist (`font-weight: 100 900`, `font-display: swap`), `font-variant-numeric: tabular-nums`. Mobil: jeden sloupec, posuvný pás hodin. Od `min-width: 1024px`: verdikt a „teď“ ve dvou sloupcích `7fr 5fr`, hodiny jako `grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr)` bez posouvání, obsah `max-width: 1100px` na střed. `:active` u tlačítek `transform: scale(0.98)`. JS: vyhledávání s 250 ms debounce na `/api/mesta`, seznam výsledků (`role="listbox"`), výběr vyplní viditelné i skryté pole, psaní do pole po výběru skrytá pole vymaže, chyba API zobrazí text z odpovědi. Posuvník aktualizuje zobrazené `%`.

- [ ] **Step 7: Ověřit naživo v prohlížeči**

```bash
POCASI_DATA_DIR=./data .venv/bin/uvicorn app.main:create_default_app --factory --port 8000
```

Otevřít `http://localhost:8000`: prázdný stav → nastavení → vyhledat „Prah“, vybrat Praha, uložit → dashboard s reálnými daty. Zkontrolovat šířku 375 px (verdikt bez scrollování) a desktop 1280 px, světlý i tmavý režim, a porovnat s předlohou.

- [ ] **Step 8: Commit** `git commit -m "feat: add web app, templates, styles and self-hosted assets"`

---

### Task 9: Nasazení do Proxmox LXC

**Files:**
- Create: `deploy/deploy.sh`, `deploy/remote-setup.sh`, `deploy/ranni-pocasi.service`, `README.md`

**Interfaces:**
- Consumes: `app.main:create_default_app`, `requirements.txt`
- Produces: `./deploy/deploy.sh root@<adresa-CT>` nasadí nebo aktualizuje aplikaci jedním příkazem.

- [ ] **Step 1: `deploy/ranni-pocasi.service`**

`User=pocasi`, `WorkingDirectory=/opt/ranni-pocasi`, `StateDirectory=ranni-pocasi`, `Environment=POCASI_DATA_DIR=/var/lib/ranni-pocasi`, `ExecStart=/opt/ranni-pocasi/.venv/bin/uvicorn app.main:create_default_app --factory --host 0.0.0.0 --port 8000`, `Restart=on-failure`, `WantedBy=multi-user.target`.

- [ ] **Step 2: `deploy/remote-setup.sh` (běží v CT jako root, idempotentní)**

Nainstaluje `python3 python3-venv` (jen pokud chybí), vytvoří systémového uživatele `pocasi` (pokud chybí), `.venv` v `/opt/ranni-pocasi` (pokud chybí), `pip install -r requirements.txt`, zkopíruje unit do `/etc/systemd/system/`, `daemon-reload`, `enable`, `restart`. `set -euo pipefail`.

- [ ] **Step 3: `deploy/deploy.sh` (běží na vývojovém počítači)**

Argument `HOST` povinný (jinak vypíše použití a skončí s chybou). Kroky: přes `ssh` doinstalovat `rsync`, pokud v CT chybí; `rsync -az --delete` z kořene repa do `/opt/ranni-pocasi/` s vyloučením `.git .venv data .superpowers ES-D-P-O- docs tests __pycache__ .pytest_cache`; `ssh $HOST bash /opt/ranni-pocasi/deploy/remote-setup.sh`; na konci vypsat `http://<host>:8000`. `set -euo pipefail`.

- [ ] **Step 4: Ověřit syntaxi**

Run: `bash -n deploy/deploy.sh deploy/remote-setup.sh && (command -v shellcheck >/dev/null && shellcheck deploy/*.sh || true)`
Expected: bez chyb.

- [ ] **Step 5: `README.md` (česky)**

Lokální vývoj (venv, testy, spuštění). Založení CT v Proxmoxu 9.2.2: šablona `debian-13-standard`, neprivilegovaný kontejner, 1 jádro, 512 MB RAM, 4 GB disk, DHCP s rezervací adresy v routeru, při vytváření vložit veřejný SSH klíč. Nasazení a aktualizace: `./deploy/deploy.sh root@<adresa>`. Kde leží data (`/var/lib/ranni-pocasi`) a logy (`journalctl -u ranni-pocasi`).

- [ ] **Step 6: Spustit všechny testy**

Run: `.venv/bin/pytest -v`
Expected: všechny PASS

- [ ] **Step 7: Commit** `git commit -m "feat: add Proxmox LXC deployment scripts and README"`
