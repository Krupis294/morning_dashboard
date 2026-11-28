# Současné úpravy narozenin: plán implementace

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Cíl:** Dvě současná uložení `/narozeniny` se sloučí bez ztráty. Střet u stejného člověka se ukáže a nic tiše nepřepíše.

**Architektura:** Každý člověk dostane trvalé `id`. Formulář si ve skrytém poli `base` nese seznam z doby zobrazení. Čistá funkce `merge(base, mine, theirs)` v novém `app/birthday_merge.py` porovná tři verze. Route `POST /narozeniny` načte soubor, sloučí ho a zapíše pod `fcntl.flock`. Při střetu vrátí 409 a označené řádky.

**Tech stack:** Python 3.13, FastAPI, Jinja2, pytest. Žádné nové závislosti.

**Spec:** [docs/superpowers/specs/2026-11-28-narozeniny-soubeh-design.md](../specs/2026-11-28-narozeniny-soubeh-design.md)

## Globální omezení

- Žádné nové závislosti. Zámek je `fcntl.flock` (jen Linux, server i vývoj běží na Linuxu).
- ID má tvar 8 malých hex znaků (`^[0-9a-f]{8}$`). Odvozené ID je `sha1(f"{name}|{day}|{month}|{year}|{index}")[:8]`, nové je `secrets.token_hex(4)`.
- Texty přesně:
  - `CONFLICT_MESSAGE = "Mezitím seznam upravil někdo jiný. Zkontroluj označené řádky a ulož znovu."`
  - `NOTE_CHANGED = "Mezitím ho někdo změnil na: {who}."`, kde `who` je `Jana, 2. 12.`, nebo s rokem `Petr, 29. 11. 1996`
  - `NOTE_DELETED = "Mezitím ho někdo smazal. Uložením ho vrátíš."`
  - `NOTE_EDITED = "Mezitím ho někdo upravil. Jestli ho chceš smazat, odeber ho."`
- Ve stránkách nesmí být `—` ani `–`. Commity bez `Co-Authored-By`. Práce probíhá na větvi `feat/narozeniny-soubeh`.

## Na co se zaměřit při review

1. Po střetu musí další uložení opravdu uložit, protože `base` je už aktuální soubor (Task 3, `test_resave_after_conflict_saves_mine`).
2. Chyba ve formuláři pošle `base` dál beze změny a neobnoví ho ze souboru. Jinak by se ztratilo, co mezitím uložil druhý (Task 3, `test_error_keeps_base`).
3. Starý soubor bez ID otevřený ve dvou prohlížečích dá stejná ID, takže sloučení funguje (Task 1, `test_load_assigns_stable_ids`; Task 3 `test_concurrent_adds_both_kept` začíná ze souboru bez ID).
4. Podvržené nebo rozbité `base` nevyhodí 500. Uloží se celý seznam jako dřív (Task 2, `test_parse_base_rejects_garbage`; Task 3, `test_missing_base_overwrites_like_before`).
5. Řádek s ID, kde uživatel smazal všechna pole, znamená smazání, ne chybu (Task 1, `test_blanked_row_with_id_is_deleted`).

---

### Task 1: ID u každého člověka

**Files:**
- Modify: `app/models.py`, `app/birthdays.py`, `app/templates/birthdays.html`, `tests/test_birthdays.py`, `tests/test_app.py`

**Interfaces (Produces):**
- `Birthday.id: str = field(default="", compare=False)` jako poslední pole. Rovnost a hash se dál počítají jen z obsahu.
- `birthdays_from_json(data) -> tuple[Birthday, ...]`: veřejná, z listu načteného z JSON. Přeskočí neplatné záznamy a doplní ID: platné a dosud neviděné ID zůstane, jinak se odvodí. Index v hashi je pozice v listu. Při kolizi se hashuje znovu s `|{index}|{pokus}`.
- `birthdays_to_json(items) -> list[dict]`: klíče `id, name, day, month, year`. Prázdné ID nahradí novým `token_hex(4)`, které se nepotká s ostatními.
- `load_birthdays` používá `birthdays_from_json`. `save_birthdays` používá `birthdays_to_json` a zapisuje přes jedinečný dočasný soubor (`tempfile.NamedTemporaryFile(dir=path.parent, delete=False)` a `os.replace`).
- `birthdays_to_values` a `birthdays_form_values` vracejí i klíč `"id"`. Pole formuláře je `bday-{k}-id`.
- `parse_birthdays_form` přenese `row["id"].strip()` do `Birthday.id`. Řádek, který má vyplněné jen ID, je prázdný a přeskočí se.

- [ ] **Step 1: Testy** (`tests/test_birthdays.py`):
  - `test_load_assigns_stable_ids`: soubor bez ID se dvěma stejnými záznamy (`Eva 1. 1.`). Dvě načtení dají stejná ID, ID obou Ev se liší a všechna odpovídají `^[0-9a-f]{8}$`.
  - `test_load_keeps_valid_ids_and_replaces_bad`: záznamy s ID `"aaaaaaaa"`, `"aaaaaaaa"`, `"XYZ"` a `5`. První si ID nechá, ostatní dostanou odvozená ID, různá od sebe i od `"aaaaaaaa"`.
  - `test_save_writes_ids_and_fills_missing`: `save_birthdays(path, [Birthday("Petr", 29, 11, 1996, "aaaaaaaa"), JANA])`. Soubor obsahuje `"id": "aaaaaaaa"` a Jana dostane jiné 8hex ID. V adresáři zbude jen `birthdays.json`.
  - `test_roundtrip_keeps_ids`: dvakrát po sobě uložit a načíst, ID se nezmění.
  - `test_parse_keeps_row_ids`: `{"bday-0-id": "aaaaaaaa", "bday-0-name": "Petr", ...}` dá `items[0].id == "aaaaaaaa"`.
  - `test_blanked_row_with_id_is_deleted`: řádek jen s `bday-0-id` dá `((), {})`.
  - Upravit `test_form_values_sorted_numerically` a `test_to_values` tak, aby slovníky měly klíč `"id"` (`""` u formuláře bez ID a skutečné ID u `to_values`, kde se PETR a JANA vytvoří s ID).
  - App test `test_birthdays_page_has_row_ids`: po `save_birthdays([Birthday("Petr", 29, 11, 1996, "aaaaaaaa")])` obsahuje GET `name="bday-0-id" value="aaaaaaaa"`.
- [ ] **Step 2:** `.venv/bin/pytest tests/test_birthdays.py tests/test_app.py -q` musí selhat.
- [ ] **Step 3: Implementace** podle Interfaces. Do makra `bday_row` přibude `<input type="hidden" name="{{ prefix }}-id" value="{{ r.id }}">` a do šablony řádku `"id": ""`.
- [ ] **Step 4:** `.venv/bin/pytest -q` musí projít celý.
- [ ] **Step 5: Commit** `feat: give every birthday a stable id`.

### Task 2: Sloučení tří verzí

**Files:**
- Create: `app/birthday_merge.py`, `tests/test_birthday_merge.py`

**Interfaces:**
- Consumes: `Birthday` s `id`, `birthdays_from_json`, `birthdays_to_json` (Task 1)
- Produces:
  - `@dataclass(frozen=True) Merged(items: tuple[Birthday, ...], notes: tuple[str | None, ...])` s vlastností `has_conflicts -> bool` (je nějaká poznámka). `notes` jde souběžně s `items`. Seřazeno podle `(month, day, name)`.
  - `merge(base, mine, theirs: Sequence[Birthday]) -> Merged`
  - `parse_base(raw: str | None) -> tuple[Birthday, ...] | None` (`None` pro chybějící, nečitelný nebo ne-list JSON)
  - `base_json(items) -> str` (JSON pro skryté pole, s ID)
  - konstanty textů z Globálních omezení

Pravidla `merge` (spec, tabulka). Rovnost obsahu je `==`, protože ID se do rovnosti nepočítá.
- Záznam v `mine` s ID, které v `base` není (nebo je v `mine` podruhé), je nový. Ve výsledku dostane `id=""`, pokud stejný obsah už není mezi novými záznamy v `theirs`. Pak se vynechá.
- Výsledky jednotlivých případů:
  - beze změny: `theirs`;
  - změnil jen jeden: jeho verze;
  - oba stejně: tatáž verze;
  - oba jinak: `mine` s ID a `NOTE_CHANGED` podle `theirs`;
  - já smazal, `theirs == base`: nic;
  - já smazal, druhý změnil: `theirs` s `NOTE_EDITED`;
  - druhý smazal, já beze změny: nic;
  - druhý smazal, já změnil: `mine` s `id=""` a `NOTE_DELETED`;
  - smazali oba: nic;
  - je jen v `theirs`: `theirs`.

- [ ] **Step 1: Testy.** Pomocník `b(id, name="Petr", day=29, month=11, year=None)` a `P = b("aaaaaaaa")`. Asserty porovnávají `[(x.id, x.name, x.year) for x in m.items]` a `m.notes`. Testy jsou pojmenované podle řádků tabulky:
  - `test_i_added`: `merge([], [b("", "Eva", 1, 1)], [])` dá `[("", "Eva", None)]` a `(None,)`.
  - `test_other_added`: `merge([], [], [b("bbbbbbbb", "Jan")])` zachová Jana.
  - `test_unchanged`, `test_only_i_changed` (můj rok 1996), `test_only_other_changed`, `test_both_same_change`.
  - `test_both_changed_differently`: můj `year=1996`, druhý `name="Petr Novák"`. Výsledek je moje verze s ID `"aaaaaaaa"` a poznámka `"Mezitím ho někdo změnil na: Petr Novák, 29. 11."`.
  - `test_i_deleted`, `test_i_deleted_other_changed` (poznámka `NOTE_EDITED`, verze druhého), `test_both_deleted`, `test_other_deleted`.
  - `test_i_changed_other_deleted`: `id == ""` a `NOTE_DELETED`.
  - `test_same_addition_once`: `merge([], [b("", "Eva", 1, 1)], [b("cccccccc", "Eva", 1, 1)])` dá jednu Evu s ID `"cccccccc"`.
  - `test_unknown_id_is_new`: `merge([], [b("deadbeef", "Eva", 1, 1)], [])` dá ID `""`.
  - `test_sorted_by_date` a `test_has_conflicts`.
  - `test_note_with_year`: druhý změnil na `year=1996` a já na `year=1995`. Poznámka zní `"Mezitím ho někdo změnil na: Petr, 29. 11. 1996."`.
  - `test_base_json_roundtrip`: `parse_base(base_json(items))` vrátí stejné záznamy i ID.
  - `test_parse_base_rejects_garbage`: `None`, `""`, `"{"`, `"5"` a `"{}"` dají `None`.
- [ ] **Step 2:** `.venv/bin/pytest tests/test_birthday_merge.py -q` musí selhat (ImportError).
- [ ] **Step 3: Implementace** podle pravidel výše. `merge` sestaví seznam dvojic (záznam, poznámka) a seřadí ho podle `(month, day, name)`.
- [ ] **Step 4:** `.venv/bin/pytest -q` musí projít celý.
- [ ] **Step 5: Commit** `feat: merge concurrent edits of the birthday list`.

### Task 3: Zámek, route a střet ve formuláři

**Files:**
- Modify: `app/birthdays.py` (`birthdays_lock`), `app/main.py`, `app/templates/birthdays.html`, `app/static/css/app.css`, `tests/test_birthdays.py`, `tests/test_app.py`

**Interfaces:**
- Consumes: `merge`, `Merged`, `parse_base`, `base_json`, `CONFLICT_MESSAGE` (Task 2)
- Produces:
  - `birthdays_lock(path: Path) -> contextmanager`: otevře `path.with_name(path.name + ".lock")` v režimu `"a"` a drží na něm `fcntl.flock(LOCK_EX)`.
  - `render_birthdays(request, rows, errors, base: str, notice: str | None = None, status=200)`. Řádek může mít klíč `"note"`.

Logika `POST /narozeniny`:

```python
items, errors = parse_birthdays_form(form, today)
if errors:
    return render(rows=birthdays_form_values(form), errors, base=form.get("base", ""), status=400)
with birthdays_lock(birthdays_path):
    theirs = load_birthdays(birthdays_path)
    base = parse_base(form.get("base"))
    merged = Merged(items, (None,) * len(items)) if base is None else merge(base, items, theirs)
    if not merged.has_conflicts:
        save_birthdays(birthdays_path, merged.items)
if merged.has_conflicts:
    rows = birthdays_to_values(merged.items) s "note" podle merged.notes
    return render(rows, {}, base=base_json(theirs), notice=CONFLICT_MESSAGE, status=409)
return RedirectResponse("/", 303)
```

GET pošle `base=base_json(load)`. V šabloně přibude `<input type="hidden" name="base" value="{{ base }}">` (autoescape) a nad řádky `<p class="notice" role="alert">` s `notice`. Pod řádkem s poznámkou je `<p class="notice notice--row">` a řádek má třídu `bday-row--conflict`. CSS: `.notice` v barvě `--warn` a `font-weight: 500`, `.bday-row--conflict` s levým okrajem `3px solid var(--warn)` a `padding-left: 10px`.

- [ ] **Step 1: Testy.**
  - `tests/test_birthdays.py::test_lock_excludes_others`: uvnitř `with birthdays_lock(path):` vyvolá druhé `open(lock, "a")` s `fcntl.flock(f, LOCK_EX | LOCK_NB)` výjimku `BlockingIOError`. Po výstupu z bloku projde.
  - `tests/test_app.py`. Pomocník `base_of(text)` vytáhne `name="base" value="..."` a vrátí ho přes `html.unescape`. Pomocník `post(client, rows, base)` složí formulář.
    - `test_concurrent_adds_both_kept`: `birthdays.json` je zapsaný ručně bez ID a obsahuje Petra. A i B udělají GET a vezmou si `base`, oba mají stejná ID. A pošle Petra a Evu, B Petra a Jana. Obojí vrátí 303 a soubor obsahuje Petra, Evu i Jana.
    - `test_delete_and_add_at_once`: A smaže Petra, B přidá Jana. Výsledek je jen Jan.
    - `test_conflict_shows_409_and_keeps_file`: druhý mezitím uložil Petra jako „Petr Novák“ a já pošlu Petra s rokem 1997. Výsledek je 409 s `CONFLICT_MESSAGE` a textem „Mezitím ho někdo změnil na: Petr Novák, 29. 11. 1996.“. Soubor má dál „Petr Novák“ a `base_of(r.text)` odpovídá aktuálnímu souboru.
    - `test_resave_after_conflict_saves_mine`: pokračování předchozího. POST s řádky z odpovědi a novým `base` vrátí 303 a v souboru je Petr 1997.
    - `test_missing_base_overwrites_like_before`: POST bez `base` uloží přesně odeslaný seznam.
    - `test_error_keeps_base`: POST s chybným řádkem a `base=X` vrátí 400 a `base_of(r.text) == X`.
- [ ] **Step 2:** testy selžou.
- [ ] **Step 3: Implementace** podle Interfaces a logiky výše.
- [ ] **Step 4:** `.venv/bin/pytest -q` musí projít celý.
- [ ] **Step 5: Commit** `feat: merge birthday saves under a file lock and show conflicts`.

## Závěrečná kontrola

- [ ] `.venv/bin/pytest -q` projde celý.
- [ ] V prohlížeči otevřít `/narozeniny` ve dvou záložkách. V jedné přidat Evu a uložit, ve druhé přidat Jana a uložit. Na `/` musí být oba.
- [ ] Vyvolat střet: v obou záložkách upravit stejného člověka. Druhé uložení ukáže hlášku a označený řádek a opakované uložení projde.
- [ ] Zkontrolovat šířku 375 px. Nakonec smazat testovací `data/birthdays.json` a `data/birthdays.json.lock`.
