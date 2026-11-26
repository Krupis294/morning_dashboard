import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx
import pytest

from app.news import NewsClient, NewsError, build_news_view, get_news, parse_feed, relative_time, thumbnail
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


NOW = datetime(2026, 11, 26, 18, 0, tzinfo=timezone.utc)  # 19:00 in Prague
PRG = ZoneInfo("Europe/Prague")


class Fetch:
    def __init__(self, fail=False):
        self.fail, self.calls = fail, 0

    def __call__(self):
        self.calls += 1
        if self.fail:
            raise NewsError("down")
        return rss([rss_item()])


def test_fresh_cache_skips_fetch(tmp_path):
    ok = Fetch()
    get_news(tmp_path / "news.json", ok, NOW)
    assert len(get_news(tmp_path / "news.json", ok, NOW + timedelta(minutes=29))) == 1 and ok.calls == 1
    get_news(tmp_path / "news.json", ok, NOW + timedelta(minutes=31))
    assert ok.calls == 2


def test_failure_uses_cache_or_nothing(tmp_path, caplog):
    path = tmp_path / "news.json"
    with caplog.at_level(logging.WARNING, logger="app.news"):
        assert get_news(path, Fetch(fail=True), NOW) == ()
    assert "down" in caplog.text
    get_news(path, Fetch(), NOW)
    assert len(get_news(path, Fetch(fail=True), NOW + timedelta(hours=2))) == 1


def test_corrupted_cache_is_ignored(tmp_path):
    path = tmp_path / "news.json"
    path.write_text("{oops")
    assert len(get_news(path, Fetch(), NOW)) == 1


def test_relative_time():
    at = lambda **kw: NOW - timedelta(**kw)
    assert relative_time(at(seconds=30), NOW) == "právě teď"
    assert relative_time(at(minutes=25), NOW) == "před 25 min"
    assert relative_time(at(hours=3, minutes=10), NOW) == "před 3 h"
    assert relative_time(datetime(2026, 11, 25, 20, 43, tzinfo=PRG), NOW) == "včera 20:43"
    assert relative_time(datetime(2026, 11, 24, 9, 0, tzinfo=PRG), NOW) == "24. 11."


def test_news_view_limit_and_order():
    articles = parse_feed(rss([rss_item(title=f"T{i}", pub=f"Thu, 26 Nov 2026 {10 + i}:00:00 +0000") for i in range(7)]))
    items = build_news_view(articles, NOW)
    assert [i.title for i in items] == ["T6", "T5", "T4", "T3", "T2"]
    assert items[0].when == "před 2 h" and items[0].image.endswith("/w240-h136-c/gitcat.jpg")
