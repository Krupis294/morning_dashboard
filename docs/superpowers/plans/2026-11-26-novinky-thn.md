# Novinky z The Hacker News: plán implementace

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Cíl:** Sekce „Novinky“ pod odjezdy s 5 nejnovějšími články z RSS The Hacker News, s náhledem, časem a úryvkem, proklik na článek.

**Spec:** [docs/superpowers/specs/2026-11-26-clanky-thn-design.md](../specs/2026-11-26-clanky-thn-design.md)

## Globální omezení

- Žádné nové závislosti. Feed `https://feeds.feedburner.com/TheHackersNews`, limit odpovědi 2 MB, timeout 4 s, cache na disku `news.json` 30 min.
- Odkazy jen `https` na `thehackernews.com` (i subdomény), obrázky jen `https` z `blogger.googleusercontent.com` zmenšené na `/w240-h136-c/`.
- Časy v `Europe/Prague`, 24h, relativně („před 25 min“, „před 3 h“, „včera 20:43“, „24. 11.“). Žádné `—` a `–`.
- Commity bez `Co-Authored-By`.

## Na co se zaměřit při review

1. Podvržený odkaz (`http://`, jiná doména, `thehackernews.com.evil.cz`) se zahodí (Task 1, `test_only_thn_links`).
2. HTML a entity v `description` skončí jako prostý text (Task 1, `test_summary_is_plain_text`).
3. Výpadek feedu s cache ukáže cache, bez cache sekci schová; stránka nikdy 500 (Task 2 a 3).
4. Obrázek, který nejde zmenšit, se vynechá místo stahování plné velikosti (Task 1, `test_thumbnail_resized_or_dropped`).

### Task 1: Parsování feedu (`app/news.py`, `tests/test_news.py`)

**Interfaces:** `@dataclass(frozen=True) Article(title: str, url: str, published: datetime, summary: str, image: str | None)` (published aware UTC); `class NewsError(Exception)`; `parse_feed(xml: bytes) -> tuple[Article, ...]`; `thumbnail(url: str | None) -> str | None`; `NewsClient(http).fetch() -> bytes`; testovací data `tests/factories.py: rss(items: list[dict]) -> bytes`, `rss_item(title, link, pub, desc, image)`.

- [ ] Testy: parsování titulku, odkazu, `pubDate` s `+0530`, `test_only_thn_links`, `test_summary_is_plain_text` (`<p>A &amp; B</p>` → `A & B`, zkrácení na 300 znaků), `test_thumbnail_resized_or_dropped` (`/s1600/` → `/w240-h136-c/`, jiná doména nebo bez segmentu → `None`), rozbité XML → `NewsError`, položka bez odkazu se přeskočí, klient: HTTP chyba → `NewsError`, odpověď nad 2 MB → `NewsError`.
- [ ] Implementace, průchod, commit `feat: parse The Hacker News RSS feed`.

### Task 2: Cache a model sekce (`app/news.py`)

**Interfaces:** `get_news(cache_path: Path, fetch: Callable[[], bytes], now: datetime, max_age=timedelta(minutes=30)) -> tuple[Article, ...]` (cache = surové XML + `fetched_at`; selhání → cache nebo `()`; zalogovat varování); `@dataclass(frozen=True) NewsItem(title, url, when: str, summary, image)`; `build_news_view(articles, now, limit=5) -> tuple[NewsItem, ...]`; `relative_time(published: datetime, now: datetime) -> str`.

- [ ] Testy: čerstvá cache nestahuje, stará stahuje, selhání s cache vrací cache, bez cache `()`, poškozená cache ignorována; `relative_time` (30 s → „právě teď“, 25 min, 3 h, včera 20:43, 24. 11.), limit 5 a řazení od nejnovějšího.
- [ ] Implementace, průchod, commit `feat: cache news and build the news view`.

### Task 3: Sekce na stránce a přepínač (`main.py`, `_news.html`, `dashboard.html`, `settings_store.py`, `settings.html`, `app.css`)

**Interfaces:** `Settings.show_news: bool = True` (JSON klíč `show_news`, chybějící = True; formulář checkbox `show_news`, nepřítomný = False); `create_app(..., news_fetch: Callable[[], bytes] | None = None)`; v `/` souběžně s počasím přes `background`.

- [ ] Testy: `/` ukazuje „Novinky“, titulek, odkaz s `target="_blank" rel="noopener noreferrer"`, `<img` se zmenšenou URL a `loading="lazy"`; bez článků sekce chybí; `show_news=False` nestahuje a sekce chybí; uložení formuláře s checkboxem i bez; starý settings.json bez klíče = zapnuto.
- [ ] Šablona podle specu (náhled vlevo 120×68, mobil 88×50, titulek + `ph-arrow-up-right`, čas, úryvek `line-clamp: 2`, odkaz „thehackernews.com“ u nadpisu), CSS, naživo mobil + desktop, světlý + tmavý.
- [ ] Commit `feat: show The Hacker News articles under departures`.
