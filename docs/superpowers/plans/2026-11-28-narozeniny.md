# Narozeniny a okna u svátku: plán implementace

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Cíl:** Čip s nejbližšími narozeninami vedle svátku, okno se všemi narozeninami, okno s kalendářem jmen na 30 dní a stránka `/narozeniny` pro správu seznamu.

**Architektura:** Seznam v `data/birthdays.json` (vzor `settings_store.py`), výpočet dalšího výskytu a věku v `app/birthdays.py`. Text čipu a řádky oken skládá `app/view.py`. Obě okna jsou nativní `<dialog>`, server je vykreslí rovnou se stránkou a malý `dialogs.js` je otevírá a zavírá. Formulář `/narozeniny` je jedna stránka a celý seznam se ukládá najednou (vzor editoru zastávek).

**Tech stack:** Python 3.13, FastAPI, Jinja2, vanilla JS, Phosphor ikony (vendored), pytest.

**Spec:** [docs/superpowers/specs/2026-11-28-narozeniny-design.md](../specs/2026-11-28-narozeniny-design.md)

## Globální omezení

- Žádné nové závislosti. Testy: `.venv/bin/pytest`.
- Data v `data_dir / "birthdays.json"`, zápis atomicky přes `.tmp` a `os.replace`.
- „Dnes“ je datum v zóně nastaveného města. Bez města (jen `/narozeniny`) platí `Europe/Prague`.
- Narození 29. 2. se v nepřestupném roce slaví 28. 2. Kdyby vyšel věk 0, bere se výskyt o rok později.
- Texty česky. Ve vykreslených stránkách nesmí být `—` ani `–` (`test_no_dashes_in_pages`).
- Barvy jen z tokenů v `:root` (tmavý režim pak funguje sám), ikony jen z Phosphoru (`ph`, `ph-fill`).
- Commity v angličtině ve stylu `feat: ...`, **bez** `Co-Authored-By`.

## Na co se zaměřit při review

1. Jméno s `<`, `>` a `&` se v čipu (Markup) escapuje (Task 3, `test_chip_escapes_names`).
2. Přelom roku: 31. 12. a narozeniny 1. 1. dávají „zítra“ a věk podle příštího roku (Task 1, `test_year_end_wrap`). Kalendář svátků přechází do ledna (Task 4).
3. Narozeniny 29. 2.: v roce 2027 se ukážou 28. 2., v roce 2028 až 29. 2. (Task 1, `test_leap_day_birthday`).
4. Ručně upravený nebo poškozený `birthdays.json` stránku neshodí. Špatné záznamy se přeskočí (Task 1 a `test_damaged_birthdays_file_keeps_page` v Task 3).
5. Kolem půlnoci: `now` je 2026-11-28 23:30 UTC, v Praze už je 29. 11., takže narozeniny 29. 11. jsou „Dnes“ (Task 3, `test_birthdays_use_city_date`).

---

### Task 1: Data a výpočet

**Files:**
- Modify: `app/models.py` (`Birthday`), `app/czech.py`
- Create: `app/birthdays.py`, `tests/test_birthdays.py`
- Modify: `tests/test_czech.py`

**Interfaces (Produces):**
- `app.models.Birthday(name: str, day: int, month: int, year: int | None)`, frozen dataclass
- `app.birthdays.next_occurrence(b: Birthday, today: date) -> date`
- `app.birthdays.Upcoming(birthday: Birthday, on: date, age: int | None, days: int)`, frozen dataclass
- `app.birthdays.upcoming(items: Iterable[Birthday], today: date) -> tuple[Upcoming, ...]`, řazeno podle `(days, name)`
- `app.birthdays.load_birthdays(path: Path) -> tuple[Birthday, ...]`, `save_birthdays(path: Path, items: Iterable[Birthday]) -> None`
- `app.czech.in_days(n: int) -> str`, `people_count(n: int) -> str`, `format_date_compact(d: date) -> str`, `MONTHS_NOMINATIVE: tuple[str, ...]` („leden“ až „prosinec“)

- [ ] **Step 1: Testy** v `tests/test_birthdays.py` (konstanty `PETR = Birthday("Petr", 29, 11, 1996)`, `JANA = Birthday("Jana", 2, 12, None)`, `LEAP = Birthday("Horymír", 29, 2, 2000)`, `TODAY = date(2026, 11, 28)`):

```python
def test_today_counts():
    assert next_occurrence(Birthday("René", 28, 11, None), TODAY) == date(2026, 11, 28)

def test_later_this_year_or_next_year():
    assert next_occurrence(PETR, TODAY) == date(2026, 11, 29)
    assert next_occurrence(Birthday("Eva", 14, 3, 1985), TODAY) == date(2027, 3, 14)

def test_year_end_wrap():
    [u] = upcoming((Birthday("Nový", 1, 1, 1990),), date(2026, 12, 31))
    assert (u.on, u.days, u.age) == (date(2027, 1, 1), 1, 37)

def test_leap_day_birthday():
    assert next_occurrence(LEAP, date(2027, 2, 1)) == date(2027, 2, 28)
    assert next_occurrence(LEAP, date(2028, 2, 28)) == date(2028, 2, 29)
    assert next_occurrence(LEAP, date(2027, 3, 1)) == date(2028, 2, 29)

def test_age_zero_moves_a_year_on():
    assert next_occurrence(Birthday("Mia", 28, 11, 2026), TODAY) == date(2027, 11, 28)

def test_upcoming_sorted_with_age():
    items = upcoming((JANA, Birthday("Eva", 14, 3, 1985), PETR), TODAY)
    assert [(u.birthday.name, u.days, u.age) for u in items] == [("Petr", 1, 30), ("Jana", 4, None), ("Eva", 106, 42)]

def test_same_day_sorted_by_name():
    items = upcoming((Birthday("Petr", 2, 12, None), JANA), TODAY)
    assert [u.birthday.name for u in items] == ["Jana", "Petr"]
```

  Dál `test_save_and_load_roundtrip_sorted` (`save_birthdays(path, [JANA, PETR, LEAP])` načte `(LEAP, PETR, JANA)` a soubor obsahuje `"year": null`), `test_missing_file_is_empty` (`()` bez varování), `test_unreadable_file_is_empty_and_logged` (`"{not json"` vrátí `()`, varování v logu `app.birthdays`) a `test_bad_entries_are_skipped`. Ten zapíše seznam s jedním dobrým záznamem PETR a s těmito špatnými, které se přeskočí: prázdné jméno, 31. 4., 29. 2. 2001, `"day": "5"`, `"year": True`, `"junk"`. Záznam bez klíče `year` se načte s `year=None`.

  V `tests/test_czech.py`:

```python
def test_in_days():
    assert [in_days(n) for n in (0, 1, 2, 4, 5, 106)] == ["dnes", "zítra", "za 2 dny", "za 4 dny", "za 5 dní", "za 106 dní"]

def test_people_count():
    assert [people_count(n) for n in (0, 1, 2, 4, 5, 12)] == ["zatím nikdo", "1 člověk", "2 lidé", "4 lidé", "5 lidí", "12 lidí"]

def test_format_date_compact():
    assert format_date_compact(date(2026, 11, 29)) == "ne 29. 11."
```

- [ ] **Step 2:** `.venv/bin/pytest tests/test_birthdays.py tests/test_czech.py -v` musí selhat (ImportError).
- [ ] **Step 3: Implementace.** Algoritmus `next_occurrence`: rok `y = today.year`. Výskyt v roce `y` je `date(y, month, day)`, ale u 29. 2. v nepřestupném roce `date(y, 2, 28)`. Pokud výskyt < `today`, `y += 1`. Pokud je zadaný rok, `y = max(y, b.year + 1)`. Věk je `on.year - year` nebo `None`. Kontrola při načtení: `name` je neprázdný `str`. `day` a `month` jsou `int` (ne `bool`) a musí platit `date(2000, month, day)`. `year` je `None` nebo `int` (ne `bool`) od 1900 do 9999 a musí platit `date(year, month, day)`. `save_birthdays` řadí podle `(month, day, name)`. JSON se zapisuje s `ensure_ascii=False` a `indent=2`. Zkratky dnů pro `format_date_compact` jsou `("po", "út", "st", "čt", "pá", "so", "ne")`.
- [ ] **Step 4:** stejný příkaz, PASS.
- [ ] **Step 5: Commit** spolu se specem a plánem:

```bash
git add app/models.py app/czech.py app/birthdays.py tests/test_birthdays.py tests/test_czech.py docs/superpowers/specs/2026-11-28-narozeniny-design.md docs/superpowers/plans/2026-11-28-narozeniny.md
git commit -m "feat: store birthdays and work out who celebrates next"
```

### Task 2: Stránka `/narozeniny`

**Files:**
- Modify: `app/birthdays.py`, `app/main.py`, `app/static/css/app.css`, `tests/test_birthdays.py`, `tests/test_app.py`
- Create: `app/templates/birthdays.html`, `app/static/js/birthdays.js`

**Interfaces:**
- Consumes: `Birthday`, `load_birthdays`, `save_birthdays`, `MONTHS_NOMINATIVE` (Task 1)
- Produces: formulářová pole `bday-{k}-name`, `bday-{k}-day`, `bday-{k}-month`, `bday-{k}-year`. Klíče chyb `bday-{k}-name`, `bday-{k}-date`, `bday-{k}-year`.
- `birthdays_form_values(form: Mapping[str, str]) -> list[dict]` (řádky `{"key", "name", "day", "month", "year"}` jako surový text, řazené podle čísla `k`)
- `birthdays_to_values(items: Iterable[Birthday]) -> list[dict]` (klíče `"0"` až `"n-1"`, rok `""` pro `None`)
- `parse_birthdays_form(form: Mapping[str, str], today: date) -> tuple[tuple[Birthday, ...] | None, dict[str, str]]`
- v `create_app`: `birthdays_path = data_dir / "birthdays.json"` a helper `_today(settings, now) -> date` (zóna města, jinak `Europe/Prague`). Task 3 ho použije znovu.

Chybové texty (přesně):

```python
ERR_NAME = "Zadej jméno, nejvýš 60 znaků."
ERR_DATE = "Vyber platný den a měsíc."
ERR_YEAR = "Zadej rok od 1900 do {year}, nebo ho nech prázdný."   # year = today.year
ERR_NO_SUCH_DAY = "Takové datum v roce {year} nebylo."            # klíč bday-{k}-date
ERR_FUTURE = "Datum narození je v budoucnu."                        # klíč bday-{k}-year
```

- [ ] **Step 1: Testy parsování** (`TODAY = date(2026, 11, 28)`, pomocník `form(*rows)` složí pole `bday-{i}-*` z n-tic `(name, day, month, year)`):
  - `test_parse_valid_rows`: `("Petr", "29", "11", "1996")` a `(" Jana ", "2", "12", "")` dají `((PETR, JANA), {})`.
  - `test_blank_rows_ignored`: řádky `("", "", "", "")` a `("  ", "", "", " ")` dají `((), {})`.
  - `test_form_values_sorted_numerically`: klíče `bday-10-*` a `bday-2-*` vrátí pořadí `["2", "10"]`.
  - `test_born_today_is_valid`: `("Mia", "28", "11", "2026")` projde.
  - `test_row_errors` přes `pytest.mark.parametrize`, řádek `(name, day, month, year)`, pak očekávaný klíč a text:
    - `("", "1", "1", "")`: `-name`, ERR_NAME
    - `("x" * 61, "1", "1", "")`: `-name`, ERR_NAME
    - `("Eva", "31", "4", "")`: `-date`, ERR_DATE
    - `("Eva", "", "5", "")`: `-date`, ERR_DATE
    - `("Eva", "1", "1", "1899")`: `-year`, „Zadej rok od 1900 do 2026, nebo ho nech prázdný.“
    - `("Eva", "1", "1", "abc")`: `-year`, totéž
    - `("Eva", "1", "1", "2027")`: `-year`, totéž
    - `("Eva", "29", "2", "2001")`: `-date`, „Takové datum v roce 2001 nebylo.“
    - `("Eva", "29", "11", "2026")`: `-year`, ERR_FUTURE

    Při chybě vrací `(None, errors)`.
- [ ] **Step 2: Testy rout** v `tests/test_app.py` (hodiny testů ukazují 2026-11-26):
  - `test_birthdays_page_lists_saved`: po `save_birthdays([PETR])` vrátí GET 200 s `value="Petr"`, `<option value="11" selected>listopad</option>`, `value="1996"`, prázdným řádkem `name="bday-1-name"` a odkazem zpět `href="/"`.
  - `test_birthdays_page_without_city(client)`: 200.
  - `test_birthdays_post_saves_and_redirects`: POST se dvěma řádky vrátí 303 s `location == "/"` a `load_birthdays(...) == (PETR, JANA)`.
  - `test_birthdays_post_error_keeps_input_and_file`: po `save_birthdays([PETR])` pošle POST s `("Eva", "31", "4", "")`. Čeká 400, text „Vyber platný den a měsíc.“ a `value="Eva"`. Soubor dál obsahuje `(PETR,)`.
  - Do `test_no_dashes_in_pages` přidat `"/narozeniny"`.
- [ ] **Step 3:** testy selžou.
- [ ] **Step 4: Implementace.** Pravidla `parse_birthdays_form`: řádek, kde jsou všechna pole po `strip()` prázdná, se přeskočí. Jméno se ořízne, je povinné a má nejvýš 60 znaků. Den a měsíc jsou `int` a musí platit `date(2000, m, d)`. Rok je prázdný (pak `None`) nebo jen číslice v rozsahu 1900 až `today.year`. S rokem musí platit `date(y, m, d)` a zároveň `date(y, m, d) <= today`. U řádku se hlásí první chyba každého pole.
  Routy: GET pošle `birthdays_to_values(load)`, POST s chybou pošle `birthdays_form_values(form)`. Obě vždy připojí jeden prázdný řádek s klíčem `max + 1`. Úspěch uloží a vrátí `RedirectResponse("/", 303)`.
  Šablona `birthdays.html` dědí z `base.html`, má titulek „Narozeniny · Dashboard“ a `page--narrow`. Hlavička je jako v `settings.html` (šipka na `/`, `h1.settings-title` „Narozeniny“). `<form class="settings bday-editor" method="post" action="/narozeniny" novalidate>`. Uvnitř je makro `bday_row(r, errors)` s `data-bday="{{ r.key }}"`. Řádek obsahuje jméno (`input--plain`), den (`<select>` s první volbou `value=""` „Den“, pak 1 až 31), měsíc (`<select>` s „Měsíc“ a `MONTHS_NOMINATIVE` s hodnotami 1 až 12) a rok (`inputmode="numeric" maxlength="4" placeholder="Rok"`). Výběry jsou zabalené v `.input` s `ph-caret-down` jako v nastavení. Dál tlačítko `data-remove="bday"` s `ph-x` a chyby pod řádkem. Pod řádky je `<template id="tpl-bday">` s klíčem `__B__` a `button.link-btn.link-btn--box[data-add="bday"]` „Přidat člověka“. Následuje help „Rok je nepovinný. S rokem se ukáže, kolikáté narozeniny slaví.“ a `button.btn` „Uložit“.
  `birthdays.js` přidává a odebírá řádky podle editoru zastávek v `settings.js` (`fromTemplate`, `nextKey`).
  CSS: `.bday-row__fields` je mřížka se dvěma řádky. Jméno vede přes celou šířku, pod ním `76px minmax(0, 1fr) 84px 36px` (den, měsíc, rok, křížek). Řádky odděluje `--line`.
- [ ] **Step 5:** `.venv/bin/pytest -q` musí projít celý.
- [ ] **Step 6: Commit** `feat: add a page for managing birthdays`.

### Task 3: Čip a okno s narozeninami na hlavní stránce

**Files:**
- Modify: `app/view.py`, `app/main.py`, `app/templates/dashboard.html`, `app/static/css/app.css`, `tests/test_view.py`, `tests/test_app.py`
- Create: `app/templates/_day_dialogs.html`, `app/static/js/dialogs.js`

**Interfaces:**
- Consumes: `upcoming`, `Upcoming`, `load_birthdays`, `in_days`, `format_date_compact`, `_today` (Task 1, 2)
- Produces: `build_dashboard_view(settings, result, now, birthdays: tuple[Birthday, ...] = ())`. Nová pole `DashboardView.birthday_chip: Markup | None` a `DashboardView.birthdays: tuple[BirthdayRow, ...]` jsou v `base`, takže je má i stav bez předpovědi.
- `@dataclass(frozen=True) BirthdayRow(date_label: str, name: str, what: str, when: str, is_today: bool)`. `what` je „30. narozeniny“ nebo „narozeniny“, `when` je výstup `in_days`.
- HTML kontrakt pro Task 4: tlačítko `[data-dialog="<id>"]` otevře `<dialog id="<id>">`, `[data-close]` uvnitř ho zavře. Třídy čipu `.chip`, `.chip__icon`, `.chip__label`, `.chip__name`, obal `.chips`.

Text čipu: `kdy` je `in_days(days)` s velkým prvním písmenem. Jména jsou v `<b>` a escapovaná.
- jeden s rokem: `Za 3 dny slaví <b>Petr</b> 30. narozeniny`
- jeden bez roku: `Za 6 dní slaví <b>Jana</b> narozeniny`
- víc ve stejný den (řazení podle jména, věk v závorce jen s rokem): `Zítra slaví narozeniny <b>Eva</b> (26), <b>Jana</b> a <b>Petr</b> (30)`

- [ ] **Step 1: Testy view.** `view_for` v `tests/test_view.py` dostane parametr `birthdays=()`. Dnes je 26. 11. 2026.
  - `test_chip_single_with_year`: `(PETR,)` dá text o Petrovi výše.
  - `test_chip_single_without_year`: `(JANA,)` dá text o Janě výše.
  - `test_chip_today`: `Birthday("Artur", 26, 11, None)` dá `Dnes slaví <b>Artur</b> narozeniny`.
  - `test_chip_same_day`: `Birthday("Petr", 27, 11, 1996)`, `Birthday("Jana", 27, 11, None)` a `Birthday("Eva", 27, 11, 2000)` dají text pro víc lidí výše. Bez Evy: `Zítra slaví narozeniny <b>Jana</b> a <b>Petr</b> (30)`.
  - `test_chip_escapes_names`: `Birthday("<i>Bob</i> & co", 26, 11, None)` dá v `str(chip)` řetězec `&lt;i&gt;Bob&lt;/i&gt; &amp; co`.
  - `test_no_birthdays`: `birthday_chip is None` a `birthdays == ()`.
  - `test_birthday_rows`: pro `(PETR, Birthday("Artur", 26, 11, None))` platí `v.birthdays == (BirthdayRow("čt 26. 11.", "Artur", "narozeniny", "dnes", True), BirthdayRow("ne 29. 11.", "Petr", "30. narozeniny", "za 3 dny", False))`.
  - `test_birthdays_use_city_date`: `now = datetime(2026, 11, 28, 23, 30, tzinfo=timezone.utc)` a `(PETR,)` dají chip začínající `Dnes slaví <b>Petr</b>`.
- [ ] **Step 2: Testy app:**
  - `test_dashboard_birthday_chip_and_dialog`: s městem a `[PETR]` obsahuje stránka `data-dialog="birthdays-dialog"`, `<dialog id="birthdays-dialog"`, `ph-cake`, „Petr“, `href="/narozeniny"` a `/static/js/dialogs.js`.
  - `test_dashboard_without_birthdays_offers_link(client_with_praha)`: obsahuje „Přidat narozeniny“ a `href="/narozeniny"`, `id="birthdays-dialog"` v ní není.
  - `test_damaged_birthdays_file_keeps_page`: `birthdays.json` s obsahem `{broken` dá 200 a „Přidat narozeniny“.
  - Upravit `test_nameday_on_dashboard` na nové třídy: `class="chip"` a `<span class="chip__label">Svátek má</span> <b class="chip__name">Artur</b>`.
- [ ] **Step 3:** testy selžou.
- [ ] **Step 4: Implementace.** `/` načte `load_birthdays(birthdays_path)` a předá ho do `build_dashboard_view`. „Dnes“ ve view je `local_now.date()`.
  V hlavičce je pod datem `.chips` (`display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px`) se svátkem a narozeninami. CSS blok `.nameday*` se přejmenuje na `.chip*` a `margin-top` se přesune na `.chips`. Čip narozenin je `<button type="button" class="chip" data-dialog="birthdays-dialog">` s ikonou `ph-fill ph-cake`. Text je `color: var(--text-2)`, `b` má `color: var(--text)` a váhu 600. Prázdný seznam: `<a class="chip chip--add" href="/narozeniny">` s `ph ph-plus` a textem „Přidat narozeniny“, bez dialogu.
  `_day_dialogs.html` (include v `dashboard.html`) obsahuje `<dialog id="birthdays-dialog" class="sheet" aria-labelledby="birthdays-title">`. Uvnitř je `.sheet__body` s paddingem, hlavička `h2` „Narozeniny“ a `button.icon-btn.icon-btn--small[data-close]` s `ph-x` a `aria-label="Zavřít"`. Řádky tvoří `<ol>`: datum, jméno tučně, `what` a `when` vpravo, `is_today` zvýrazní pozadím `--accent-soft`. Dole je `a.link-btn` „Upravit seznam“ na `/narozeniny` s `ph-arrow-right`.
  CSS `.sheet`: `padding: 0; border: 0`, `width: min(440px, calc(100vw - 32px))`, `max-height: min(80dvh, 640px)`, seznam se posouvá uvnitř, `background: var(--surface)`, `color: var(--text)`, `border-radius: var(--radius-block)`, `::backdrop` poloprůhledně černý.
  `dialogs.js` se načítá s `defer`, kdykoli `view` není `none`. Obsah:

```js
// Open the name-day and birthday dialogs from their chips; close on ✕ or a click on the backdrop.
document.addEventListener("click", (e) => {
  const opener = e.target.closest("[data-dialog]");
  if (opener) return document.getElementById(opener.dataset.dialog)?.showModal();
  if (e.target.closest("[data-close]")) return e.target.closest("dialog").close();
  if (e.target instanceof HTMLDialogElement) e.target.close(); // the dialog itself is only hit outside .sheet__body
});
```

- [ ] **Step 5:** `.venv/bin/pytest -q` musí projít celý.
- [ ] **Step 6: Commit** `feat: show the next birthday next to the name day`.

### Task 4: Okno s kalendářem svátků

**Files:**
- Modify: `app/namedays.py`, `app/view.py`, `app/templates/dashboard.html`, `app/templates/_day_dialogs.html`, `tests/test_namedays.py`, `tests/test_view.py`, `tests/test_app.py`

**Interfaces:**
- Consumes: kontrakt dialogu a `.chip` (Task 3), `format_date_compact`
- Produces: `@dataclass(frozen=True) NamedayEntry(day: date, name: str, is_name: bool)` a `upcoming_namedays(today: date, days: int = 30) -> tuple[NamedayEntry, ...]` v `namedays.py`. `NamedayRow(when: str, date_label: str, name: str, is_name: bool, is_today: bool)` a `DashboardView.namedays: tuple[NamedayRow, ...]` (v `base`) ve `view.py`. `when` je „dnes“, „zítra“ nebo `""`.

- [ ] **Step 1: Testy:**

```python
def test_upcoming_namedays_cross_the_year():
    assert upcoming_namedays(date(2026, 12, 30), 3) == (
        NamedayEntry(date(2026, 12, 30), "David", True),
        NamedayEntry(date(2026, 12, 31), "Silvestr", True),
        NamedayEntry(date(2027, 1, 1), "Nový rok", False))

def test_upcoming_namedays_default_30_days():
    days = upcoming_namedays(date(2026, 11, 28))
    assert len(days) == 30 and days[0].name == "René" and days[-1].day == date(2026, 12, 27)

def test_no_leap_day_in_common_year():
    assert [e.name for e in upcoming_namedays(date(2027, 2, 28), 2)] == ["Lumír", "Bedřich"]
```

  View: `test_nameday_rows`. Pro 26. 11. platí `v.namedays[0] == NamedayRow("dnes", "čt 26. 11.", "Artur", True, True)`, `v.namedays[1].when == "zítra"`, `v.namedays[2].when == ""` a `len(v.namedays) == 30`.
  App: `test_nameday_dialog`. Stránka obsahuje `data-dialog="namedays-dialog"`, `<dialog id="namedays-dialog"` a „Xenie“ (27. 11.).
- [ ] **Step 2:** testy selžou.
- [ ] **Step 3: Implementace.** Čip svátku se změní na `<button type="button" class="chip" data-dialog="namedays-dialog">` a obsah zůstane stejný. Do `_day_dialogs.html` přibude `<dialog id="namedays-dialog">` „Svátky“ se stejnou kostrou: sloupec `when`, datum a jméno. Dny s `is_name == False` mají `color: var(--text-3)`, dnešek je zvýrazněný. Odkaz dole tu není.
- [ ] **Step 4:** `.venv/bin/pytest -q` musí projít celý.
- [ ] **Step 5: Commit** `feat: open a 30-day name-day calendar from the name-day chip`.

### Task 5: Odkaz v Nastavení a README

**Files:**
- Modify: `app/main.py` (`render_settings` dostane `birthday_count`), `app/templates/settings.html`, `README.md`, `tests/test_app.py`

- [ ] **Step 1: Testy:**
  - `test_settings_links_birthdays(client)`: obsahuje `href="/narozeniny"` a „zatím nikdo“.
  - `test_settings_shows_birthday_count`: po uložení `[PETR, JANA]` obsahuje „2 lidé“.
- [ ] **Step 2:** testy selžou.
- [ ] **Step 3: Implementace.** Za sekci Novinky přibude `<section class="field" aria-labelledby="bdays-title">` s `h2.field__label` „Narozeniny“, `a.link-btn` „Upravit narozeniny“ (`ph-cake`) a `p.help` s `people_count(n)`. Počet se načte i pro vykreslení s chybou (400). V README v části Provoz změnit „Data (nastavení a poslední předpověď)“ na „Data (nastavení, narozeniny a poslední předpověď)“.
- [ ] **Step 4:** `.venv/bin/pytest -q` musí projít celý.
- [ ] **Step 5: Commit** `feat: link the birthday list from settings`.

## Závěrečná kontrola

- [ ] `.venv/bin/pytest -q` projde celý.
- [ ] Spustit `preview_start {name: "ranni-pocasi"}` (data v `./data`) a ověřit:
  - Na `/narozeniny` přidat 3 lidi: jednoho s rokem, jednoho bez roku a jednoho na 29. 2.
  - Na `/` vidět čip vedle svátku a otevřít a zavřít obě okna křížkem, klávesou Esc i klikem mimo okno.
  - Odkaz „Upravit seznam“ vede na `/narozeniny`.
  - Zkontrolovat šířku 375 px (čip se zalomí, žádné vodorovné posouvání) a tmavý režim.
  - Konzole bez chyb. Nakonec pořídit screenshot.
