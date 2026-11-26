# Odjezdy DPO: plán implementace

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Cíl:** Sekce s odjezdy MHD Ostrava (DPO) pod počasím, zastávky a směry nastavitelné v nastavení, s animovanou tramvají podle minut do nejbližšího spoje.

**Architektura:** Nový klient `app/dpo.py` volá neoficiální API dashboard.dpo.cz. `app/departures.py` drží krátkou cache v paměti, stahuje zastávky souběžně a skládá čistý model pro šablonu. Server vykreslí sekci jako součást hlavní stránky i samostatně na `GET /odjezdy`. `departures.js` ji každých 30 s vymění a mezi tím odpočítává minuty. Zastávky jsou součástí `Settings` a ukládají se do `settings.json`.

**Technologie:** stávající (FastAPI, Jinja2, httpx, pytest), `concurrent.futures`, vanilla JS, inline SVG + CSS transition.

**Spec:** [docs/superpowers/specs/2026-11-26-odjezdy-dpo-design.md](../specs/2026-11-26-odjezdy-dpo-design.md), předloha [2026-11-26-odjezdy-dpo-mockup.html](../specs/2026-11-26-odjezdy-dpo-mockup.html), původní spec [2026-11-26-ranni-pocasi-design.md](../specs/2026-11-26-ranni-pocasi-design.md).

## Globální omezení

- Žádné nové běhové závislosti. `constraints.txt` beze změny.
- UI česky, časy ve 24h formátu (`format_time`), zóna odjezdů `Europe/Prague`. V textech žádné `—` ani `–`.
- Jediný akcent stránky, linky bez barev, zpoždění ve varovné barvě `--warn`.
- 5 spojů na směr, spoje pod 1 minutou skryté, minuty zaokrouhlené dolů, škála tramvaje 15 min.
- Obnova 30 s, serverová cache 20 s na zastávku, celkový timeout stahování 4 s, plné načtení stránky po 15 min skrytí.
- Zpoždění = skutečný minus plánovaný odjezd, nikdy `departureDelay`.
- Vlastní SVG tramvaje, žádné cizí obrázky ani logo DPO. `prefers-reduced-motion` vypíná pohyb.
- Složka `ES-D-P-O-` se nemění.
- Commit zprávy bez `Co-Authored-By`.

## Na co se zaměřit při review

1. Timestamp v milisekundách (> 10^12) musí dát stejný výsledek jako v sekundách (Task 2, `test_millisecond_timestamps`).
2. Nástupiště se porovnává přesně: směr s nástupištěm „1“ nesmí brát „10“ ani „11“ (ESP kód měl `in str(...)`) (Task 4, `test_platform_match_is_exact`).
3. Pomalá nebo spadlá zastávka nesmí zdržet stránku přes 4 s ani shodit ostatní zastávky (Task 3, `test_slow_stop_does_not_block_others`).
4. Starý `settings.json` bez klíče `stops` se načte bez ztráty ostatních hodnot (Task 1, `test_old_settings_file_without_stops`).
5. Formulář s mezerami v indexech (JS přidává a maže karty) se uloží ve správném pořadí a prázdné karty se zahodí (Task 1, `test_form_stops_gaps_and_empty_rows`).

## Struktura souborů

```
app/models.py                 # + Direction, Stop, Settings.stops
app/settings_store.py         # + stops v load/save, parse_stops_form, stops_form_values
app/dpo.py                    # DpoError, Trip, StopBoard, parse_stop, DpoClient
app/departures.py             # DepartureService (cache, souběh), build_departures_view + view dataclassy
app/main.py                   # create_app(..., departures=None), GET /odjezdy, napojení do / a nastavení
app/templates/_departures.html, _tram.svg.html, dashboard.html, settings.html
app/static/js/departures.js, app/static/js/settings.js, app/static/css/app.css
tests/factories.py            # + raw_stop(), trip()
tests/test_dpo.py, test_departures.py, test_settings_store.py, test_app.py
```

---

### Task 1: Zastávky v nastavení (model, uložení, formulář)

**Files:** Modify `app/models.py`, `app/settings_store.py`; Test `tests/test_settings_store.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) Direction(name: str, platforms: tuple[str, ...])`
  - `@dataclass(frozen=True) Stop(code: str, directions: tuple[Direction, ...])`
  - `Settings.stops: tuple[Stop, ...] = ()` (nové poslední pole)
  - `parse_stops_form(form: Mapping[str, str]) -> tuple[tuple[Stop, ...], dict[str, str]]`
  - `stops_form_values(form: Mapping[str, str]) -> list[dict]` a `stops_to_values(stops: tuple[Stop, ...]) -> list[dict]` (tvar pro šablonu: `[{"key": "0", "code": "Z50146", "directions": [{"key": "0", "platforms": "1", "name": "Poruba"}]}]`)
  - `parse_settings_form` vrací `Settings` včetně `stops` a slučuje chyby z `parse_stops_form`.
- Pole formuláře: `stop-<i>-code`, `stop-<i>-dir-<j>-platforms`, `stop-<i>-dir-<j>-name`; `<i>`, `<j>` libovolná nezáporná celá čísla, pořadí podle číselné hodnoty. Klíče chyb: `stop-<i>-code`, `stop-<i>-dirs`, `stop-<i>-dir-<j>-platforms`, `stop-<i>-dir-<j>-name`.

- [ ] **Step 1: Padající testy**

```python
TREB = Stop("Z50146", (Direction("Poruba", ("1",)), Direction("Centrum", ("2",))))
STOP_FORM = {"stop-0-code": "Z50146", "stop-0-dir-0-platforms": "1", "stop-0-dir-0-name": "Poruba",
             "stop-0-dir-1-platforms": "2", "stop-0-dir-1-name": "Centrum"}

def test_roundtrip_with_stops(tmp_path):
    s = Settings(location=PRAHA, stops=(TREB,))
    save_settings(tmp_path / "s.json", s)
    assert load_settings(tmp_path / "s.json") == s

def test_old_settings_file_without_stops(tmp_path):
    path = tmp_path / "s.json"
    save_settings(path, Settings(location=PRAHA, prob_threshold=40))
    data = json.loads(path.read_text()); del data["stops"]; path.write_text(json.dumps(data))
    assert load_settings(path) == Settings(location=PRAHA, prob_threshold=40)

def test_form_with_stops():
    s, errors = parse_settings_form({**VALID, **STOP_FORM})
    assert errors == {} and s.stops == (TREB,)

def test_form_stops_gaps_and_empty_rows():
    form = {**VALID, "stop-7-code": "Z2", "stop-7-dir-3-platforms": "3", "stop-7-dir-3-name": "B",
            "stop-2-code": "Z1", "stop-2-dir-9-platforms": "1, 4", "stop-2-dir-9-name": "A",
            "stop-2-dir-10-platforms": "", "stop-2-dir-10-name": "",
            "stop-5-code": "", "stop-5-dir-0-platforms": "", "stop-5-dir-0-name": ""}
    s, errors = parse_settings_form(form)
    assert errors == {}
    assert s.stops == (Stop("Z1", (Direction("A", ("1", "4")),)), Stop("Z2", (Direction("B", ("3",)),)))

def test_stop_validation_messages():
    _, e = parse_settings_form({**VALID, **STOP_FORM, "stop-0-code": "Z 50"})
    assert e["stop-0-code"] == "Zadej kód zastávky, třeba Z50146."
    _, e = parse_settings_form({**VALID, **STOP_FORM, "stop-0-dir-0-platforms": "1;2"})
    assert e["stop-0-dir-0-platforms"] == "Zadej čísla nástupišť oddělená čárkou."
    _, e = parse_settings_form({**VALID, **STOP_FORM, "stop-0-dir-1-name": " "})
    assert e["stop-0-dir-1-name"] == "Zadej název směru."
    _, e = parse_settings_form({**VALID, "stop-0-code": "Z50146"})
    assert e["stop-0-dirs"] == "Přidej aspoň jeden směr."

def test_stops_form_values_roundtrip():
    assert stops_to_values((TREB,))[0]["directions"][1] == {"key": "1", "platforms": "2", "name": "Centrum"}
    assert stops_form_values(STOP_FORM) == stops_to_values((TREB,))
```

`TREB` a `STOP_FORM` dát do `tests/factories.py`.

- [ ] **Step 2: Ověřit pád** `.venv/bin/pytest tests/test_settings_store.py -q` → FAIL
- [ ] **Step 3: Implementovat.** Kód `^[A-Za-z0-9]{2,20}$`, nástupiště po rozdělení čárkou a ořezu `^[A-Za-z0-9]{1,5}$`, název ořezaný neprázdný. Řádek směru s prázdným nástupištěm i názvem se zahodí, karta s prázdným kódem a bez neprázdných směrů se zahodí. JSON: `"stops": [{"code": …, "directions": [{"name": …, "platforms": [...]}]}]`; chybějící klíč = `()`. `_form_values` v `main.py` se v tomto tasku nemění.
- [ ] **Step 4: Ověřit průchod** `.venv/bin/pytest -q` → vše PASS
- [ ] **Step 5: Commit** `git commit -m "feat: store DPO stops and directions in settings"`

---

### Task 2: Klient DPO

**Files:** Create `app/dpo.py`; Modify `tests/factories.py`; Test `tests/test_dpo.py`

**Interfaces:**
- Produces:
  - `class DpoError(Exception)`
  - `@dataclass(frozen=True) Trip(line: str, headsign: str, platform: str, scheduled: datetime, realtime: datetime)` (aware UTC)
  - `@dataclass(frozen=True) StopBoard(name: str, trips: tuple[Trip, ...])`
  - `parse_stop(raw: dict) -> StopBoard` (`DpoError` když `status != "ok"` nebo chybí klíče)
  - `class DpoClient: __init__(self, http: httpx.Client)`, `stop(self, code: str, now: datetime, timeout: float = 4.0) -> StopBoard`
- Produces (`tests/factories.py`): `NOW_TS = 1795726135`, `trip(line, headsign, platform, in_s, delay_s=0, ms=False) -> dict` (realtime = `NOW_TS + in_s`, scheduled = realtime - delay_s), `raw_stop(trips: list[dict], name="Třebovická", status="ok") -> dict` ve tvaru odpovědi ze specu.

- [ ] **Step 1: Padající testy**

```python
def test_parse_stop():
    b = parse_stop(raw_stop([trip("8", "Poruba,vozovna", "1", 300, delay_s=65)]))
    assert b.name == "Třebovická"
    t = b.trips[0]
    assert (t.line, t.headsign, t.platform) == ("8", "Poruba,vozovna", "1")
    assert t.realtime == datetime.fromtimestamp(NOW_TS + 300, timezone.utc)
    assert t.realtime - t.scheduled == timedelta(seconds=65)

def test_millisecond_timestamps():
    assert parse_stop(raw_stop([trip("4", "Martinov", "1", 120, ms=True)])).trips[0].realtime == \
        datetime.fromtimestamp(NOW_TS + 120, timezone.utc)

def test_error_status_raises():
    with pytest.raises(DpoError):
        parse_stop(raw_stop([], status="error"))
    with pytest.raises(DpoError):
        parse_stop({"status": "ok", "data": {}})

def test_request_shape():
    seen = {}
    def handler(request):
        seen["url"] = str(request.url); seen["body"] = json.loads(request.content)
        seen["origin"] = request.headers["origin"]
        return httpx.Response(200, json=raw_stop([]))
    DpoClient(httpx.Client(transport=httpx.MockTransport(handler))).stop("Z50146", datetime.fromtimestamp(NOW_TS, timezone.utc))
    assert seen["url"] == "https://dashboard.dpo.cz/api/server"
    assert seen["origin"] == "https://dashboard.dpo.cz"
    assert seen["body"]["endpoint"] == f"navi/group/stoptimes?numberOfDepartures=30&groupID=Z50146&startTime={NOW_TS}&lineID="

def test_http_error_raises():
    with pytest.raises(DpoError):
        DpoClient(httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(502)))).stop("Z1", datetime.now(timezone.utc))
```

- [ ] **Step 2: Ověřit pád** → FAIL
- [ ] **Step 3: Implementovat** podle specu (hlavičky `Content-Type`, `Origin`, `Referer`; `httpx.HTTPError`, ne-2xx, nevalidní JSON → `DpoError`). Kód zastávky vkládat až po validaci z Tasku 1 (do URL se nedostane nic jiného než `[A-Za-z0-9]`).
- [ ] **Step 4: Ověřit průchod** → PASS
- [ ] **Step 5: Commit** `git commit -m "feat: add DPO departures client"`

---

### Task 3: Stahování s cache a souběhem

**Files:** Create `app/departures.py`; Test `tests/test_departures.py`

**Interfaces:**
- Consumes: `DpoClient.stop`, `StopBoard`, `DpoError`
- Produces: `class DepartureService: __init__(self, fetch: Callable[[str, datetime], StopBoard], ttl: timedelta = timedelta(seconds=20), timeout: float = 4.0)`, `boards(self, codes: Sequence[str], now: datetime) -> dict[str, StopBoard | None]` (`None` = selhalo nebo nestihlo timeout). Selhání se loguje (`logging.getLogger(__name__).warning`).

- [ ] **Step 1: Padající testy**

```python
def test_cache_within_ttl(): ...            # 2 volání po 10 s → fetch zavolán 1x; po 21 s → 2x
def test_failed_stop_is_none_others_ok(): ...  # "Z1" vyhodí DpoError, "Z2" vrátí board → {"Z1": None, "Z2": board}
def test_failure_is_not_cached(): ...       # po selhání další volání hned zkusí znovu
def test_slow_stop_does_not_block_others():
    def fetch(code, now):
        if code == "SLOW": time.sleep(2)
        return StopBoard(code, ())
    svc = DepartureService(fetch, timeout=0.3)
    start = time.monotonic(); r = svc.boards(["SLOW", "FAST"], NOW)
    assert time.monotonic() - start < 1.0 and r["SLOW"] is None and r["FAST"].name == "FAST"
```

Každý test s konkrétními `assert` podle komentáře (počítadlo volání ve fake `fetch`).

- [ ] **Step 2: Ověřit pád** → FAIL
- [ ] **Step 3: Implementovat.** Sdílený `ThreadPoolExecutor(max_workers=4)`, `concurrent.futures.wait(..., timeout=self.timeout)` přes všechny chybějící zastávky naráz. Dokončený pozdní výsledek se smí uložit do cache. Zámek kolem cache.
- [ ] **Step 4: Ověřit průchod** → PASS
- [ ] **Step 5: Commit** `git commit -m "feat: fetch DPO stops in parallel with a short cache"`

---

### Task 4: Model sekce odjezdů

**Files:** Modify `app/departures.py`; Test `tests/test_departures.py`

**Interfaces:**
- Consumes: `Stop`, `Direction`, `StopBoard`, `Trip`, `format_time`
- Produces:
  - `@dataclass(frozen=True) DepartureRow(line: str, headsign: str, minutes: int, time: str, delay: int, ts: int)` (`ts` unix sekundy skutečného odjezdu, pro JS)
  - `@dataclass(frozen=True) DirectionView(name: str, rows: tuple[DepartureRow, ...], tram_pos: float | None)` (`None` = šedá tramvaj na začátku)
  - `@dataclass(frozen=True) StopView(title: str, failed: bool, directions: tuple[DirectionView, ...])`
  - `@dataclass(frozen=True) DeparturesView(updated: str, stops: tuple[StopView, ...])`
  - `build_departures_view(stops: tuple[Stop, ...], boards: Mapping[str, StopBoard | None], now: datetime) -> DeparturesView`
  - konstanty `MAX_ROWS = 5`, `TRAM_SCALE_MIN = 15`

- [ ] **Step 1: Padající testy** (`now = datetime.fromtimestamp(NOW_TS, timezone.utc)`, 21:28:55 v Praze)

```python
def board(*trips): return parse_stop(raw_stop(list(trips)))

def test_rows_minutes_floor_and_hide_under_one():
    v = build_departures_view((TREB,), {"Z50146": board(
        trip("4", "Martinov", "1", 59), trip("8", "Poruba,vozovna", "1", 119), trip("7", "Výškovice", "2", 600, delay_s=125))}, NOW)
    poruba, centrum = v.stops[0].directions
    assert [(r.line, r.minutes) for r in poruba.rows] == [("8", 1)]
    assert poruba.rows[0].headsign == "Poruba, vozovna"
    assert centrum.rows[0].delay == 2 and centrum.rows[0].time == "21:38"
    assert v.updated == "21:28" and v.stops[0].title == "Třebovická"

def test_platform_match_is_exact():
    v = build_departures_view((Stop("Z1", (Direction("A", ("1",)),)),), {"Z1": board(trip("9", "X", "11", 300))}, NOW)
    assert v.stops[0].directions[0].rows == ()

def test_max_five_rows_sorted():
    trips = [trip(str(i), "X", "1", 60 * (10 - i) + 30) for i in range(8)]
    rows = build_departures_view((TREB,), {"Z50146": board(*trips)}, NOW).stops[0].directions[0].rows
    assert len(rows) == 5 and [r.minutes for r in rows] == sorted(r.minutes for r in rows)

def test_tram_position():
    def pos(in_s):
        return build_departures_view((TREB,), {"Z50146": board(trip("4", "X", "1", in_s))}, NOW).stops[0].directions[0].tram_pos
    assert pos(90) == pytest.approx(1 - 1 / 15) and pos(20 * 60) == 0.0
    assert build_departures_view((TREB,), {"Z50146": board()}, NOW).stops[0].directions[0].tram_pos is None

def test_failed_stop():
    s = build_departures_view((TREB,), {"Z50146": None}, NOW).stops[0]
    assert s.failed and s.title == "Z50146" and s.directions == ()
```

- [ ] **Step 2: Ověřit pád** → FAIL
- [ ] **Step 3: Implementovat.** Minuty `floor((realtime - now) / 60 s)`, skrýt `< 1`, řadit podle `realtime`. Zpoždění `round((realtime - scheduled) / 60 s)`, ukazovat jen `>= 1` (v modelu 0 jinak). Cíl `re.sub(r",\s*", ", ", headsign)`. `tram_pos = 1 - min(rows[0].minutes, 15) / 15`. Časy přes `ZoneInfo("Europe/Prague")`.
- [ ] **Step 4: Ověřit průchod** → PASS
- [ ] **Step 5: Commit** `git commit -m "feat: build departures view with tram position"`

---

### Task 5: Sekce na stránce, `/odjezdy`, tramvaj a obnova

**Files:** Modify `app/main.py`, `app/templates/dashboard.html`, `app/static/css/app.css`; Create `app/templates/_departures.html`, `app/templates/_tram.svg.html`, `app/static/js/departures.js`; Test `tests/test_app.py`

**Interfaces:**
- Consumes: `DepartureService.boards`, `build_departures_view`, `load_settings`
- Produces: `create_app(data_dir, client, clock, departures: DepartureService | None = None)`; `create_default_app` vytvoří `DepartureService(DpoClient(httpx.Client(...)).stop)`. `GET /odjezdy` vrací HTML fragment `_departures.html` (bez zastávek prázdný řetězec, status 200).

- [ ] **Step 1: Padající testy** (fake služba: `boards()` vrací `{"Z50146": board(...)}` nebo `None`; settings uložené s `stops=(TREB,)`)

```python
def test_dashboard_shows_departures(...):   # "Odjezdy" a "Třebovická" a "Poruba, vozovna" v GET /
def test_departures_hidden_without_stops(client_with_praha): assert 'id="departures"' not in client_with_praha.get("/").text
def test_departures_fragment(...):          # GET /odjezdy: 200, obsahuje 'id="departures"' a 'data-ts="' a 'aktualizováno'
def test_departures_failed_stop(...):       # boards → None: "Odjezdy teď nejdou načíst." a počasí "Vezmi si deštník." dál na stránce
def test_departures_shown_when_weather_down(...):  # failing weather client + stops: "Nemám předpověď." i "Třebovická"
def test_empty_direction(...):              # board bez spojů: "Teď nic nejede."
```

- [ ] **Step 2: Ověřit pád** → FAIL
- [ ] **Step 3: Implementovat routy a šablony.** `_departures.html`: `<section id="departures" class="departures" data-refresh="/odjezdy">`, nadpis „Odjezdy“ a vpravo `<span class="departures__updated">aktualizováno {{ updated }}</span>`. Pro každou zastávku název, `failed` → „Odjezdy teď nejdou načíst.“. Pro každý směr název, koleje s tramvají (`{% include "_tram.svg.html" %}` uvnitř `.rail`, styl `--pos: {{ tram_pos or 0 }}`, třída `tram--idle` při `None`), řádky `<li class="dep" data-ts="{{ r.ts }}">` s linkou, cílem, `<span class="dep__min">{{ r.minutes }} min</span>` a časem, zpoždění `<span class="late">+{{ r.delay }}</span>`. Prázdný směr „Teď nic nejede.“. V `dashboard.html` include za počasím v obou větvích s městem (i `no_data`).
- [ ] **Step 4: SVG tramvaje** `_tram.svg.html`: boční pohled, `viewBox="0 0 120 32"`, dva články se zaobleným předkem vpravo, skříň `#4fa3e0`, bílý pruh dole, 4 bílé dveře, tmavá okna a čelo, pantograf čarou, kolečka. `role="img" aria-label="Tramvaj"`. Barvy jen v SVG (nejsou to tokeny stránky). `tram--idle` přebarví skříň na šedou přes CSS (`fill` přes třídu).
- [ ] **Step 5: CSS.** `.rail` (koleje: dvě tenké linky, vpravo značka zastávky `ph-map-pin` nebo svislá tyč se štítkem), `.rail__track { width: calc(100% - 72px) }`, `.tram { transform: translateX(calc(var(--pos) * 100%)); transition: transform 1.2s cubic-bezier(0.16,1,0.3,1) }` (tram uvnitř obalu šířky dráhy). Na počítači směry jedné zastávky vedle sebe (`grid-template-columns: repeat(auto-fit, minmax(280px, 1fr))`). `@media (prefers-reduced-motion: reduce)` bez transition. `.departures__updated--stale` ve varovné barvě.
- [ ] **Step 6: `departures.js`.** Každých 30 s `fetch(section.dataset.refresh)`; při úspěchu před výměnou zapamatovat `--pos` každého směru (podle pořadí), vložit nové HTML, nastavit starou pozici, v dalším `requestAnimationFrame` novou (plynulý posun); při prvním načtení start z 0 (přijetí zleva). Každých 15 s přepočítat `X min` z `data-ts` a `Date.now()`, skrýt řádky pod 1 min, posunout tramvaj podle prvního viditelného řádku, prázdný směr → `tram--idle`. Dva neúspěchy za sebou → text „neaktuální, naposledy HH:MM“ + třída `--stale`. `visibilitychange`: skryto → pauza; viditelné → okamžitá obnova, a pokud bylo skryto > 15 min, `location.reload()`. Načíst skript `defer` jen když sekce existuje.
- [ ] **Step 7: Ověřit průchod** `.venv/bin/pytest -q` → PASS
- [ ] **Step 8: Naživo.** Spustit `ranni-pocasi` z `.claude/launch.json`, v nastavení zatím ručně do `data/settings.json` přidat Třebovickou (Task 6 doplní UI). Zkontrolovat mobil 375 px a desktop 1280 px, světlý i tmavý režim, přijetí tramvaje, odpočet (počkat minutu), chování při vypnutí sítě není nutné.
- [ ] **Step 9: Commit** `git commit -m "feat: show DPO departures with animated tram under the weather"`

---

### Task 6: Editor zastávek v nastavení

**Files:** Modify `app/main.py`, `app/templates/settings.html`, `app/static/js/settings.js`, `app/static/css/app.css`; Test `tests/test_app.py`

**Interfaces:**
- Consumes: `stops_to_values`, `stops_form_values`, `parse_settings_form`
- Produces: kontext šablony `stops` (seznam z `stops_to_values` / při chybě `stops_form_values(form)`), `stop_names: dict[str, str]` (známé názvy z poslední úspěšné odpovědi služby, metoda `DepartureService.known_name(code) -> str | None` přidaná zde).

- [ ] **Step 1: Padající testy**

```python
def test_settings_shows_stop_cards(...):    # uložená TREB: 'name="stop-0-code" value="Z50146"' a 'value="Centrum"' v GET /nastaveni
def test_settings_post_saves_stops(client, tmp_path):
    r = client.post("/nastaveni", data={**VALID, **STOP_FORM}, follow_redirects=False)
    assert r.status_code == 303 and load_settings(tmp_path / "settings.json").stops == (TREB,)
def test_settings_stop_error_keeps_input(client):
    r = client.post("/nastaveni", data={**VALID, **STOP_FORM, "stop-0-code": "Z 1"})
    assert r.status_code == 400 and "Zadej kód zastávky, třeba Z50146." in r.text and 'value="Z 1"' in r.text
```

- [ ] **Step 2: Ověřit pád** → FAIL
- [ ] **Step 3: Šablona** podle předlohy: sekce „Odjezdy“ před `Uložit`, karta na zastávku (hlavička s názvem z `stop_names` a kódem, koš), pole kódu, řádky směrů (nástupiště, název, křížek), „Přidat směr“, nápověda, chyby pod poli. Pod kartami „Přidat zastávku“. Prázdné šablony karty a řádku v `<template>` pro JS.
- [ ] **Step 4: JS** v `settings.js`: přidání karty a směru klonováním `<template>` s novými indexy (čítač od největšího existujícího + 1), odebrání karty a řádku. Server pořadí a mezery v indexech zvládá (Task 1).
- [ ] **Step 5: Ověřit průchod** → PASS
- [ ] **Step 6: Naživo:** přidat Třebovickou (Z50146, 1 Poruba, 2 Centrum), uložit, zkontrolovat odjezdy na hlavní stránce, přidat třetí směr „3, 4“ Bus 39, odebrat ho, chybový stav kódu.
- [ ] **Step 7: Commit** `git commit -m "feat: edit DPO stops in settings"`
