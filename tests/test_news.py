from datetime import datetime, timezone

import httpx
import pytest

from app.news import NewsClient, NewsError, parse_feed, thumbnail
from tests.factories import THN_IMG, rss, rss_item


def _client(handler) -> NewsClient:
    return NewsClient(httpx.Client(transport=httpx.MockTransport(handler)))


def test_parse_feed():
    a = parse_feed(rss([rss_item()]))[0]
    assert a.title.startswith("North Korea-Linked PolinRider")
    assert a.url == "https://thehackernews.com/2026/11/north-korea-linked-polinrider-poisons.html"
    assert a.published == datetime(2026, 11, 26, 15, 13, 41, tzinfo=timezone.utc)
    assert a.summary.startswith("The threat actors")
    assert a.image == "https://blogger.googleusercontent.com/img/b/R29vZ2xl/AVvXsE/w240-h136-c/gitcat.jpg"


def test_only_thn_links():
    links = ["http://thehackernews.com/a.html", "https://evil.cz/a.html", "https://thehackernews.com.evil.cz/a",
             "javascript:alert(1)", "https://www.thehackernews.com/ok.html", "https://thehackernews.com/ok2.html"]
    urls = [a.url for a in parse_feed(rss([rss_item(link=link) for link in links]))]
    assert urls == ["https://www.thehackernews.com/ok.html", "https://thehackernews.com/ok2.html"]


def test_item_without_link_or_date_is_skipped():
    articles = parse_feed(rss([rss_item(link=None), rss_item(pub="not a date"), rss_item()]))
    assert len(articles) == 1


def test_summary_is_plain_text():
    a = parse_feed(rss([rss_item(desc="<p>A &amp; B <b>bold</b></p>")]))[0]
    assert a.summary == "A & B bold"
    long = parse_feed(rss([rss_item(desc="word " * 200)]))[0]
    assert len(long.summary) <= 300 and long.summary.endswith("…")


def test_thumbnail_resized_or_dropped():
    assert thumbnail(THN_IMG).endswith("/w240-h136-c/gitcat.jpg")
    assert thumbnail(THN_IMG.replace("/s1600/", "/w1200-h630-p-k-no-nu/")).endswith("/w240-h136-c/gitcat.jpg")
    assert thumbnail("https://evil.cz/img/s1600/x.jpg") is None
    assert thumbnail("http://blogger.googleusercontent.com/img/s1600/x.jpg") is None
    assert thumbnail("https://blogger.googleusercontent.com/img/x.jpg") is None
    assert thumbnail(None) is None


def test_broken_xml_raises():
    with pytest.raises(NewsError):
        parse_feed(b"<rss><channel><item>")


def test_client_errors():
    with pytest.raises(NewsError):
        _client(lambda r: httpx.Response(503)).fetch()
    with pytest.raises(NewsError):
        _client(lambda r: httpx.Response(200, content=b"x" * (2 * 1024 * 1024 + 1))).fetch()
    assert _client(lambda r: httpx.Response(200, content=rss([]))).fetch().startswith(b"<?xml")
