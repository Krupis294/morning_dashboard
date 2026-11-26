# Články z The Hacker News pod odjezdy: návrh

Datum: 2026-11-26
Stav: schváleno (výchozí odpovědi, kromě otázky 2: s obrázky)
Navazuje na: [2026-11-26-ranni-pocasi-design.md](2026-11-26-ranni-pocasi-design.md), [2026-11-26-odjezdy-dpo-design.md](2026-11-26-odjezdy-dpo-design.md)

## Záměr

Na ranní stránce (Dashboard) pod odjezdy MHD přibude sekce s nejnovějšími články z The Hacker News (thehackernews.com, zpravodajství o kyberbezpečnosti). Uživatel si ráno projede titulky a článek, který ho zaujme, otevře proklikem na původní web.

## Cíle

- Sekce „Novinky“ pod odjezdy s nejnovějšími články: titulek, čas vydání, krátký úryvek.
- Proklik otevře článek na thehackernews.com v nové záložce.
- Načtení stránky se kvůli článkům nezpomalí a výpadek zdroje nerozbije zbytek stránky.

## Mimo rozsah

- Čtení celého článku uvnitř Dashboardu (kopírování obsahu cizího webu).
- Překlad do češtiny.
- Notifikace o nových článcích.

## Čeho se vyvarovat

- Stahování a ukládání celých článků nebo obrázků z cizího webu.
- Odkazy, které by mohly vést jinam než na thehackernews.com (podvržený feed).
- Pomalé ranní načtení kvůli dalšímu zdroji.

## Zdroj dat (ověřeno 2026-11-26)

Oficiální RSS feed: `https://feeds.feedburner.com/TheHackersNews` (RSS 2.0, cca 60 kB, 50 položek).

Každá položka (`channel/item`) má:
- `title` (anglicky),
- `link` (např. `https://thehackernews.com/2026/11/north-korea-linked-polinrider-poisons.html`),
- `pubDate` v RFC 822 s indickou zónou (`Thu, 26 Nov 2026 20:43:41 +0530`),
- `description` (úvodní odstavec, prostý text, může obsahovat HTML entity),
- `enclosure` s obrázkem z blogger.googleusercontent.com (plné rozlišení 1600 px).

## Zvažované přístupy

1. **Server stáhne RSS feed, zpracuje ho a vykreslí sekci spolu se stránkou.** Krátká cache na disku. Stejný princip jako počasí. **Doporučeno.**
2. Stahování HTML stránky thehackernews.com a vytahování článků. Křehké (změna webu to rozbije), proti smyslu feedu, který web nabízí právě pro tento účel. Zamítnuto.
3. Prohlížeč stahuje feed sám. Feedburner nepovoluje cizí původ (CORS) a telefon by pokaždé stahoval celý feed. Zamítnuto.

## Návrh

### Hlavní stránka

Sekce „Novinky“ pod odjezdy (stejná šířka a styl karet jako odjezdy, na počítači přes celou šířku). Vpravo od nadpisu odkaz „thehackernews.com“ na hlavní stránku webu.

```
Novinky                                   thehackernews.com
┌───────────────────────────────────────────────────────┐
│ North Korea-Linked PolinRider Poisons Over 7,600 ↗    │
│ GitHub Repositories to Spread Malware                 │
│ před 2 h                                              │
│ The threat actors behind the PolinRider campaign      │
│ have been observed planting a Python loader ...       │
├───────────────────────────────────────────────────────┤
│ Most Wanted: The Phishing Kits and Techniques ...  ↗  │
│ před 6 h                                              │
└───────────────────────────────────────────────────────┘
```

- Počet článků: **5** (viz otevřené otázky).
- Řádek článku: titulek (celý řádek je odkaz), pod ním čas vydání, pod tím úryvek zkrácený na 2 řádky (CSS `line-clamp`).
- Čas vydání relativně: „před 25 min“, „před 3 h“, starší než den „včera 20:43“, jinak „24. 11.“. Časy převedené do `Europe/Prague`, 24h formát.
- Odkaz: `target="_blank" rel="noopener noreferrer"`, ikona šipky ven (Phosphor `ph-arrow-up-right`).
- Náhled obrázku vlevo od titulku (rozhodnutí uživatele). Obrázek z `enclosure` se nebere v plném rozlišení (1600 px, cca 380 kB), ale zmenšený přímo serverem Bloggeru: segment cesty `/s1600/` (obecně `/s<číslo>/` nebo `/w..-h..(-c)/`) se nahradí `/w240-h136-c/` (ověřeno: 2026-11-26, cca 15 kB). Zobrazení 120×68 px, `loading="lazy"`, `referrerpolicy="no-referrer"`, `alt=""` (titulek je hned vedle). Povolen jen `https` z `blogger.googleusercontent.com`; jiný nebo nezmenšitelný obrázek se vynechá a článek se ukáže bez náhledu. Na mobilu je náhled 88×50 px.
- Chyba zdroje a žádná data v cache: sekce se nezobrazí vůbec (není to důležitá informace pro ranní rozhodování). Chyba zdroje a cache existuje: zobrazí se články z cache bez hlášky.
- Texty článků zůstávají anglicky, popisky stránky česky.

### Stahování a cache

- Server stahuje feed nejvýš jednou za **30 minut**. Uložená kopie leží na disku (`data/news.json`), takže přežije restart služby.
- Stahuje se souběžně s počasím a odjezdy (stávající `background` pool v `create_app`), timeout **4 s**. Když nestihne, stránka použije cache.
- Bez obnovy přes JavaScript: články se nemění po minutách, stačí načtení stránky (to už se děje po 15 min skrytí karty).

### Bezpečnost

- Odkaz se použije jen tehdy, když je `https` a doména je `thehackernews.com` (nebo její subdoména). Jinak se položka zahodí.
- Úryvek se převede na prostý text (odstranit HTML značky, dekódovat entity) a zkrátí na cca 300 znaků. Šablona ho escapuje jako vše ostatní.
- XML se parsuje standardním `xml.etree.ElementTree` s limitem velikosti odpovědi 2 MB. Python 3.13 v Debianu 13 má expat s ochranou proti „billion laughs“. Nová závislost (`defusedxml`) není potřeba.
- User-Agent stejný jako u ostatních požadavků (`ranni-pocasi`), žádné osobní údaje.

### Nastavení

- Přepínač „Zobrazovat novinky“ (výchozí zapnuto) v nastavení pod odjezdy. Vypnuto = nic se nestahuje ani nezobrazuje.

## Struktura (pro plán)

- `app/news.py`: `Article(title, url, published, summary)`, `parse_feed(xml: bytes) -> tuple[Article, ...]`, `NewsClient.fetch() -> bytes`, `get_news(cache_path, fetch, now, max_age=30 min) -> tuple[Article, ...]` (vzor `forecast_cache.py`).
- `app/templates/_news.html`, include v `dashboard.html` pod odjezdy.
- `Settings.show_news: bool = True`, checkbox ve formuláři.
- Testy: parsování vzorku feedu (uložený výřez reálného XML jako testovací data), filtr domény, HTML v úryvku, zóna `+0530`, relativní časy, cache a výpadek, routa `/` se sekcí i bez ní, vypnuté novinky.

## Otázky pro uživatele (zodpovězeno)

Platí výchozí volby, kromě obrázků:

1. **Kolik článků?** Výchozí 5. Alternativa: 3 a odkaz „další“, nebo 10.
2. **Obrázky?** Rozhodnuto: ano, malý náhled vlevo od titulku.
3. **Zvýraznit nové od poslední návštěvy?** Výchozí ne. Alternativa: tečka u článků vydaných od posledního otevření stránky (pamatovalo by se v prohlížeči).
4. **Jen The Hacker News, nebo víc zdrojů?** Výchozí jen THN, napevno. Alternativa: seznam RSS adres v nastavení (stejný kód, víc práce v nastavení a ve filtru domén).

## Odhad práce

Menší než odjezdy: jeden nový modul, jedna šablona, jeden přepínač v nastavení. Zhruba 4 úkoly v plánu (parsování, cache, sekce na stránce, nastavení).
