"""Latest articles from The Hacker News, via its official RSS feed."""

import html
import json
import logging
import os
import re
import threading
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import SplitResult, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

import httpx

from app.czech import format_time

log = logging.getLogger(__name__)

FEED_URL = "https://feeds.feedburner.com/TheHackersNews"
MAX_BYTES = 2 * 1024 * 1024
SUMMARY_MAX = 300
ARTICLE_HOST = "thehackernews.com"
IMAGE_HOST = "blogger.googleusercontent.com"
THUMB_SIZE = "w240-h136-c"
MAX_AGE = timedelta(minutes=30)
RETRY_AFTER = timedelta(minutes=5)
# Generous on purpose: the page does not wait for this (see NewsService), and a dead DNS
# server alone can delay a request by 5 s or more.
FETCH_TIMEOUT_S = 20.0
SHOWN = 5
LOCAL_TZ = ZoneInfo("Europe/Prague")
# Blogger serves any size when the size segment before the file name is replaced.
_SIZE_SEGMENT = re.compile(r"/(?:s\d+|w\d+-h\d+)(?:-[^/]*)?/(?=[^/]+$)")


class NewsError(Exception):
    """The feed could not be fetched or parsed."""


@dataclass(frozen=True)
class Article:
    title: str
    url: str
    published: datetime  # aware UTC
    summary: str
    image: str | None


_UNSAFE_URL = re.compile(r"[\\\s\x00-\x1f\x7f]")


def _plain_https(url: str) -> SplitResult | None:
    """Parsed https URL without tricks that browsers and Python read differently."""
    if _UNSAFE_URL.search(url):
        return None  # e.g. "https://evil.cz\\@thehackernews.com": browsers treat "\\" as "/"
    try:
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.username or parts.password or parts.port is not None:
            return None
    except ValueError:
        return None
    return parts


def _article_url(url: str) -> str | None:
    parts = _plain_https(url)
    host = (parts.hostname or "").lower() if parts else ""
    if not (host == ARTICLE_HOST or host.endswith("." + ARTICLE_HOST)):
        return None
    return urlunsplit(("https", host, parts.path, parts.query, ""))


def thumbnail(url: str | None) -> str | None:
    """Small version of a feed image, or None when it is not a resizable Blogger image."""
    parts = _plain_https(url) if url else None
    if parts is None or (parts.hostname or "").lower() != IMAGE_HOST:
        return None
    path, count = _SIZE_SEGMENT.subn(f"/{THUMB_SIZE}/", parts.path, count=1)
    if not count:
        return None  # never fall back to the full 1600 px image
    return urlunsplit(("https", IMAGE_HOST, path, "", ""))


def _plain_text(text: str) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > SUMMARY_MAX:
        text = text[: SUMMARY_MAX - 1].rsplit(" ", 1)[0].rstrip(" ,.;:") + "…"
    return text


def parse_feed(xml: bytes) -> tuple[Article, ...]:
    try:
        root = ET.fromstring(xml)
    except (ET.ParseError, LookupError, ValueError) as exc:  # LookupError: unknown declared encoding
        raise NewsError(f"Broken feed: {exc}") from exc
    articles = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = _article_url((item.findtext("link") or "").strip())
        if not title or not link:
            continue
        try:
            published = parsedate_to_datetime(item.findtext("pubDate") or "")
        except (TypeError, ValueError):
            continue
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)  # "-0000" means UTC, not server time
        published = published.astimezone(timezone.utc)
        enclosure = item.find("enclosure")
        articles.append(Article(
            title=title,
            url=link,
            published=published,
            summary=_plain_text(item.findtext("description") or ""),
            image=thumbnail(enclosure.get("url") if enclosure is not None else None),
        ))
    return tuple(articles)


class NewsClient:
    def __init__(self, http: httpx.Client, url: str = FEED_URL, timeout: float = FETCH_TIMEOUT_S):
        self._http = http
        self._url = url
        self._timeout = timeout

    def fetch(self) -> bytes:
        deadline = time.monotonic() + self._timeout  # httpx timeouts are per read, not per request
        try:
            with self._http.stream("GET", self._url, timeout=self._timeout) as response:
                response.raise_for_status()
                body = bytearray()
                for chunk in response.iter_bytes():
                    body.extend(chunk)
                    if len(body) > MAX_BYTES:
                        raise NewsError("Feed is larger than 2 MB")
                    if time.monotonic() > deadline:
                        raise NewsError(f"Feed took longer than {self._timeout:.0f} s")
        except (httpx.HTTPError, httpx.StreamError, httpx.InvalidURL, httpx.CookieConflict) as exc:
            raise NewsError(str(exc)) from exc
        return bytes(body)


@dataclass(frozen=True)
class _Cache:
    xml: str | None
    fetched_at: datetime | None
    failed_at: datetime | None
    articles: tuple[Article, ...]


def _aware(value) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else None


def _read_cache(path: Path) -> _Cache:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        xml = data.get("xml")
        articles = parse_feed(xml.encode("utf-8")) if xml else ()
        return _Cache(xml, _aware(data.get("fetched_at")), _aware(data.get("failed_at")), articles)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, NewsError):
        return _Cache(None, None, None, ())


def _write_cache(path: Path, cache: _Cache) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f"{path.suffix}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps({
            "xml": cache.xml,
            "fetched_at": cache.fetched_at.isoformat() if cache.fetched_at else None,
            "failed_at": cache.failed_at.isoformat() if cache.failed_at else None,
        }), encoding="utf-8")
        os.replace(tmp, path)
    except OSError as exc:
        log.warning("Could not cache news: %s", exc)


def cached_news(cache_path: Path) -> tuple[Article, ...]:
    """Whatever is cached, without fetching (used when a fetch takes too long)."""
    return _read_cache(cache_path).articles


def get_news(
    cache_path: Path, fetch: Callable[[], bytes], now: datetime, max_age: timedelta = MAX_AGE
) -> tuple[Article, ...]:
    """Articles from a cache younger than max_age, else freshly fetched, else the old cache.

    After a failed fetch the feed is left alone for RETRY_AFTER, so an outage does not slow
    down every page load.
    """
    cache = _read_cache(cache_path)
    if cache.fetched_at and now - cache.fetched_at < max_age:
        return cache.articles
    if cache.failed_at and now - cache.failed_at < RETRY_AFTER:
        return cache.articles
    try:
        xml = fetch()
        articles = parse_feed(xml)
    except NewsError as exc:
        log.warning("News feed failed: %s", exc)
        _write_cache(cache_path, _Cache(cache.xml, cache.fetched_at, now, ()))
        return cache.articles
    _write_cache(cache_path, _Cache(xml.decode("utf-8", "replace"), now, None, ()))
    return articles


class NewsService:
    """Keeps the cached feed fresh. One fetch at a time, on its own thread: a slow feed never
    holds up the page, and whatever arrives late is stored for the next visit."""

    def __init__(self, cache_path: Path, fetch: Callable[[], bytes]):
        self._cache_path = cache_path
        self._fetch = fetch
        self._lock = threading.Lock()
        self._running: Future | None = None
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="news")

    def refresh(self, now: datetime, max_age: timedelta = MAX_AGE) -> Future:
        """Fetch if the cache is older than max_age; joins a fetch that is already running."""
        with self._lock:
            if self._running is None or self._running.done():
                self._running = self._pool.submit(get_news, self._cache_path, self._fetch, now, max_age)
            return self._running

    def articles(self, now: datetime, wait_s: float) -> tuple[Article, ...]:
        """Fresh articles if they are ready within wait_s, else the cached ones."""
        try:
            return self.refresh(now).result(timeout=wait_s)
        except TimeoutError:
            pass  # still fetching; the result will be there next time
        except Exception:  # articles are optional: never let them break the page
            log.exception("News refresh failed")
        return cached_news(self._cache_path)


@dataclass(frozen=True)
class NewsItem:
    title: str
    url: str
    when: str
    summary: str
    image: str | None


def relative_time(published: datetime, now: datetime) -> str:
    seconds = (now - published).total_seconds()
    if seconds < 60:
        return "právě teď"
    if seconds < 3600:
        return f"před {int(seconds // 60)} min"
    local, today = published.astimezone(LOCAL_TZ), now.astimezone(LOCAL_TZ).date()
    if local.date() == today:
        return f"před {int(seconds // 3600)} h"
    if local.date() == today - timedelta(days=1):
        return f"včera {format_time(local)}"
    return f"{local.day}. {local.month}."


def build_news_view(articles: tuple[Article, ...], now: datetime, limit: int = SHOWN) -> tuple[NewsItem, ...]:
    newest = sorted(articles, key=lambda a: a.published, reverse=True)[:limit]
    return tuple(
        NewsItem(title=a.title, url=a.url, when=relative_time(a.published, now), summary=a.summary, image=a.image)
        for a in newest
    )
