"""Latest articles from The Hacker News, via its official RSS feed."""

import html
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit, urlunsplit

import httpx

FEED_URL = "https://feeds.feedburner.com/TheHackersNews"
MAX_BYTES = 2 * 1024 * 1024
SUMMARY_MAX = 300
ARTICLE_HOST = "thehackernews.com"
IMAGE_HOST = "blogger.googleusercontent.com"
THUMB_SIZE = "w240-h136-c"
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


def _is_article_url(url: str) -> bool:
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    return parts.scheme == "https" and (host == ARTICLE_HOST or host.endswith("." + ARTICLE_HOST))


def thumbnail(url: str | None) -> str | None:
    """Small version of a feed image, or None when it is not a resizable Blogger image."""
    if not url:
        return None
    parts = urlsplit(url)
    if parts.scheme != "https" or (parts.hostname or "").lower() != IMAGE_HOST:
        return None
    path, count = _SIZE_SEGMENT.subn(f"/{THUMB_SIZE}/", parts.path, count=1)
    if not count:
        return None  # never fall back to the full 1600 px image
    return urlunsplit(parts._replace(path=path, query="", fragment=""))


def _plain_text(text: str) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > SUMMARY_MAX:
        text = text[: SUMMARY_MAX - 1].rsplit(" ", 1)[0].rstrip(" ,.;:") + "…"
    return text


def parse_feed(xml: bytes) -> tuple[Article, ...]:
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise NewsError(f"Broken feed: {exc}") from exc
    articles = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        if not title or not _is_article_url(link):
            continue
        try:
            published = parsedate_to_datetime(item.findtext("pubDate") or "").astimezone(timezone.utc)
        except (TypeError, ValueError):
            continue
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
    def __init__(self, http: httpx.Client, url: str = FEED_URL, timeout: float = 4.0):
        self._http = http
        self._url = url
        self._timeout = timeout

    def fetch(self) -> bytes:
        try:
            with self._http.stream("GET", self._url, timeout=self._timeout) as response:
                response.raise_for_status()
                body = bytearray()
                for chunk in response.iter_bytes():
                    body.extend(chunk)
                    if len(body) > MAX_BYTES:
                        raise NewsError("Feed is larger than 2 MB")
        except httpx.HTTPError as exc:
            raise NewsError(str(exc)) from exc
        return bytes(body)
