# Narozeniny vedle svátku: návrh

Datum: 2026-11-28
Stav: schváleno
Navazuje na: [2026-11-26-ranni-pocasi-design.md](2026-11-26-ranni-pocasi-design.md)

## Záměr

Na Dashboardu vedle čipu se svátkem přibude čip s nejbližšími narozeninami ze seznamu, který si uživatel vede sám. Když má člověk zadaný rok narození, čip ukáže, kolikáté narozeniny slaví. Bez roku jen to, že slaví narozeniny. Klik na čip otevře okno se všemi dalšími narozeninami. Stejné okno dostane i svátek: kalendář jmen na 30 dní dopředu.

## Cíle

- Čip „nejbližší narozeniny“ vedle čipu se svátkem, vždy s tím, kdo slaví nejdřív (dnes počítaje).
- Okno se seznamem všech narozenin seřazených od nejbližších.
- Okno u svátku s kalendářem jmen na 30 dní (dnes a 29 dalších dní).
- Samostatná stránka `/narozeniny` pro správu seznamu, odkaz na ni jen z Nastavení (a z čipu „Přidat narozeniny“, když je seznam prázdný).

## Mimo rozsah

- Upozornění a notifikace předem.
- Import z kontaktů (vCard, Google).
- Svátky lidí ze seznamu (varianta B, zamítnuto uživatelem).
- Přihlášení. Stránka zůstává jen pro domácí síť jako dosud.

## Čeho se vyvarovat

- Poškozený nebo ručně upravený `birthdays.json` nesmí shodit hlavní stránku.
- Ztráta zadaných dat při neúspěšném uložení (chyba ve formuláři nic nepřepíše).
- Zpomalení hlavní stránky (vše se počítá lokálně, nic se nestahuje).

## Zvažované přístupy

1. **Samostatná stránka `/narozeniny` a soubor `birthdays.json`.** Nastavení zůstane krátké, chyba v řádku narozenin neblokuje uložení města a zastávek. **Vybráno uživatelem**, s odkazem z Nastavení.
2. Sekce v Nastavení, data v `settings.json`. Nejméně kódu, ale Nastavení se protáhne a jeden špatný řádek zablokuje celý formulář.
3. SQLite s přidáváním a mazáním po jednom. Pro desítky lidí zbytečně moc kódu (schéma, endpointy, JS) bez přínosu.

## Návrh

### Data

`data/birthdays.json`, seznam záznamů:

```json
[
  {"name": "Petr", "day": 14, "month": 3, "year": 1996},
  {"name": "Jana", "day": 2, "month": 12, "year": null}
]
```

- Zápis atomicky přes dočasný soubor a `os.replace` (stejně jako `settings.json`).
- Načtení: neplatný záznam se přeskočí. Nečitelný soubor znamená prázdný seznam a varování v logu. Stránka se nerozbije.
- Ukládá se seřazené podle měsíce, dne a jména.

### Výpočet

- „Dnes“ je datum v časové zóně nastaveného města (jako datum v hlavičce).
- Další výskyt: letos, pokud ještě nebyl (dnešek se počítá), jinak příští rok.
- Narození 29. 2.: v nepřestupném roce slaví 28. 2.
- Věk = rok výskytu − rok narození. Vyšel by 0 (narozen letos, ještě neslavil)? Pak se bere výskyt o rok později.

### Čip na hlavní stránce

Čipy svátku a narozenin stojí vedle sebe (`flex-wrap`, na úzkém mobilu se narozeniny zalomí pod svátek). Oba jsou tlačítka, která otevřou okno. Ikona narozenin: Phosphor `ph-fill ph-cake`.

```
┌─────────────────────────┐ ┌──────────────────────────────────────┐
│ 🎁 Svátek má Ondřej      │ │ 🎂 Zítra slaví Petr 30. narozeniny    │
└─────────────────────────┘ └──────────────────────────────────────┘
```

Text čipu:

- kdy: „Dnes“, „Zítra“, „Za 2 dny“ až „Za 4 dny“, „Za 5 dní“ a dál;
- jeden člověk s rokem: „Zítra slaví **Petr** 30. narozeniny“;
- jeden člověk bez roku: „Zítra slaví **Petr** narozeniny“;
- víc lidí ve stejný den: „Zítra slaví narozeniny **Petr** (30) a **Jana**“, při třech a víc „Petr (30), Jana a Eva“.

Prázdný seznam: místo čipu nenápadný odkaz-čip „+ Přidat narozeniny“ na `/narozeniny`.

### Okno s narozeninami

Nativní `<dialog>`, obsah vykreslí server rovnou se stránkou. Malý skript `dialogs.js` okno otevře, zavře křížkem, klikem mimo okno a klávesou Esc.

```
Narozeniny                                     ✕
──────────────────────────────────────────────
ne 29. 11.   Petr     30. narozeniny     zítra
st 2. 12.    Jana     narozeniny      za 4 dny
so 14. 3.    Eva      41. narozeniny  za 106 dní
```

- Všichni ze seznamu, seřazení podle dalšího výskytu. Dnešní řádek je zvýrazněný.
- Datum s dnem v týdnu, jméno, „N. narozeniny“ nebo „narozeniny“, relativně „dnes / zítra / za N dní“.
- Bez odkazu na úpravy: seznam se upravuje jen z Nastavení (rozhodnutí uživatele po první verzi).

### Okno se svátky

Stejný `<dialog>`, kalendář jmen od dneška na 30 dní:

```
Svátky                                          ✕
──────────────────────────────────────────────
dnes   so 28. 11.   René
zítra  ne 29. 11.   Zina
       po 30. 11.   Ondřej
       ...
```

- Dnešek je zvýrazněný.
- Dny bez jména (státní svátky jako Boží hod vánoční) jsou ztlumené, se jménem svátku.

### Stránka `/narozeniny`

Vzhled jako Nastavení (šipka zpět, nadpis „Narozeniny“). Jeden formulář, uloží se celý seznam najednou.

```
←  Narozeniny

Jméno                 Den   Měsíc       Rok
[Petr             ]  [14▾] [březen ▾]  [1996]  ✕
[Jana             ]  [ 2▾] [prosinec▾] [    ]  ✕
[                 ]  [  ▾] [       ▾]  [    ]  ✕
+ Přidat člověka

Rok je nepovinný. S rokem se ukáže, kolikáté narozeniny slaví.

[ Uložit ]
```

- Řádek: jméno (text), den (výběr 1–31), měsíc (výběr leden až prosinec), rok (text, `inputmode="numeric"`, nepovinný), tlačítko odebrat.
- Na mobilu: jméno přes celou šířku, pod ním den, měsíc, rok a křížek na jednom řádku.
- „Přidat člověka“ přidá řádek (JS jako u zastávek). Bez JS je na konci vždy jeden prázdný řádek.
- Úplně prázdný řádek se ignoruje.
- Kontroly (chyba u konkrétního řádku, stránka se vrátí s kódem 400 a vyplněnými hodnotami):
  - jméno povinné, nejvýš 60 znaků;
  - den a měsíc musí existovat aspoň v přestupném roce (29. 2. ano, 31. 4. ne);
  - rok 1900 až letos, datum s rokem musí existovat (29. 2. 2001 ne) a nesmí být v budoucnu.
- Po uložení přesměrování na hlavní stránku (jako Nastavení).

### Nastavení

Nová sekce „Narozeniny“ s odkazem „Upravit narozeniny“ a počtem lidí („1 člověk“, „3 lidé“, „12 lidí“, „zatím nikdo“).

## Struktura (pro plán)

- `app/birthdays.py`: `Birthday(name, day, month, year | None)`, `load_birthdays(path)`, `save_birthdays(path, items)`, `parse_birthdays_form(form)`, `next_occurrence(b, today)`, `upcoming(items, today)` (seřazené záznamy s datem výskytu, věkem a počtem dní).
- `app/namedays.py`: `upcoming_namedays(today, days=30)`.
- `app/czech.py`: „za N dní“ se správným tvarem, měsíce v 1. pádě pro výběr.
- `app/view.py`: data pro čip a obě okna. Na hlavní stránce se počítá jen tehdy, když je nastavené město.
- `app/main.py`: `GET /narozeniny`, `POST /narozeniny`, načtení seznamu v `/`.
- Šablony: `birthdays.html`, okna v `dashboard.html` (případně `_dialogs.html`), sekce v `settings.html`.
- `app/static/js/dialogs.js`, `app/static/js/birthdays.js` (přidat a odebrat řádek), CSS pro čipy, okna a řádky.
- Testy: další výskyt (dnes, zítra, přelom roku, 29. 2.), věk, věk 0, tvary „za N dní“, texty čipu (jeden, víc lidí, s rokem i bez), kontroly formuláře, poškozený soubor, routy `/narozeniny` GET a POST, hlavní stránka s prázdným a neprázdným seznamem, kalendář svátků na 30 dní přes přelom roku.

## Rozhodnutí, která jsem udělal sám (k ověření)

- Okno svátků začíná dneškem a má 30 dní včetně dneška.
- Narozeniny 29. 2. se v nepřestupném roce slaví 28. 2.
- Po uložení seznamu přesměrování na hlavní stránku.
- Nečitelný `birthdays.json` se chová jako prázdný seznam. Další uložení ho přepíše.
- Bez JavaScriptu se okna neotevřou. Seznam narozenin je pořád dostupný na `/narozeniny`.

## Odhad práce

Zhruba jako odjezdy: nový modul s daty a výpočtem, nová stránka s formulářem, dvě okna a úprava hlavičky. Asi 5 úkolů v plánu (data a výpočet, stránka `/narozeniny`, čip a okno narozenin, okno svátků, odkaz v Nastavení).
