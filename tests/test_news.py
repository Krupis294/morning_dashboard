import itertools
import logging
import threading
import time
from types import SimpleNamespace
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx
import pytest

from app.news import (NewsClient, NewsError, NewsService, build_news_view, get_news, parse_feed, relative_time,
                      thumbnail)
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
             "javascript:alert(1)", "https://evil.cz\\@thehackernews.com/x", "https://u:p@thehackernews.com/x",
             "https://thehackernews.com:8443/x", "https://thehackernews.com/a b",
             "https://www.thehackernews.com/ok.html", "https://thehackernews.com/ok2.html"]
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
    assert thumbnail("https://evil.cz\\@blogger.googleusercontent.com/img/s1600/x.jpg") is None
    assert thumbnail("https://blogger.googleusercontent.com:444/img/s1600/x.jpg") is None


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
    get_news(path, Fetch(), NOW + timedelta(minutes=6))  # after the retry pause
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


def test_unknown_encoding_raises_news_error():
    with pytest.raises(NewsError):
        parse_feed(b'<?xml version="1.0" encoding="bogus"?><rss/>')


def test_date_without_zone_is_utc():
    a = parse_feed(rss([rss_item(pub="Thu, 26 Nov 2026 10:00:00 -0000")]))[0]
    assert a.published == datetime(2026, 11, 26, 10, 0, tzinfo=timezone.utc)


def test_fetch_has_a_total_deadline():
    def slow_body():
        for _ in range(10):
            time.sleep(0.2)
            yield b"<"

    client = NewsClient(httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, content=slow_body()))),
                        timeout=0.5)
    start = time.monotonic()
    with pytest.raises(NewsError):
        client.fetch()
    assert time.monotonic() - start < 1.2


def test_failure_pauses_retries(tmp_path):
    path = tmp_path / "news.json"
    get_news(path, Fetch(), NOW)
    fail = Fetch(fail=True)
    get_news(path, fail, NOW + timedelta(minutes=31))
    assert len(get_news(path, fail, NOW + timedelta(minutes=33))) == 1 and fail.calls == 1
    get_news(path, fail, NOW + timedelta(minutes=37))
    assert fail.calls == 2
    nothing = Fetch(fail=True)
    other = tmp_path / "other.json"
    get_news(other, nothing, NOW)
    get_news(other, nothing, NOW + timedelta(minutes=1))
    assert nothing.calls == 1


def test_five_second_dns_stall_does_not_lose_the_feed(monkeypatch):
    # Production: a dead first DNS server made every request start 5 s late, and the
    # complete feed was then thrown away for missing a 4 s deadline.
    clock = itertools.chain([0.0], itertools.repeat(5.2))
    monkeypatch.setattr("app.news.time", SimpleNamespace(monotonic=lambda: next(clock)))
    assert _client(lambda r: httpx.Response(200, content=rss([rss_item()]))).fetch().startswith(b"<?xml")


def test_slow_feed_shows_cache_now_and_is_stored_for_next_time(tmp_path):
    release = threading.Event()

    def slow():
        release.wait(5)
        return rss([rss_item(title="New")])

    path = tmp_path / "news.json"
    get_news(path, Fetch(), NOW)
    service = NewsService(path, slow)
    later = NOW + timedelta(hours=1)
    assert not any(a.title == "New" for a in service.articles(later, wait_s=0.1))
    release.set()
    service.refresh(later).result(timeout=5)
    assert [a.title for a in service.articles(later, wait_s=1)] == ["New"]


def test_only_one_fetch_runs_at_a_time(tmp_path):
    release = threading.Event()
    calls = []

    def slow():
        calls.append(1)
        release.wait(5)
        return rss([rss_item()])

    service = NewsService(tmp_path / "news.json", slow)
    running = service.refresh(NOW)
    for _ in range(3):
        service.articles(NOW, wait_s=0.05)
    release.set()
    running.result(timeout=5)
    assert calls == [1]


def test_unexpected_error_still_shows_cached_articles(tmp_path):
    def boom():
        raise RuntimeError("unexpected")

    path = tmp_path / "news.json"
    get_news(path, Fetch(), NOW)
    assert len(NewsService(path, boom).articles(NOW + timedelta(hours=1), wait_s=1)) == 1
