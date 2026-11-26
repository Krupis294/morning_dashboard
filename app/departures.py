"""Fetch DPO departures for the configured stops and shape them for the page."""

import logging
import math
import re
import threading
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.czech import format_time
from app.dpo import DpoError, StopBoard
from app.models import Stop

MAX_ROWS = 5
TRAM_SCALE_MIN = 15
DPO_TZ = ZoneInfo("Europe/Prague")

log = logging.getLogger(__name__)


class DepartureService:
    """Fetches several stops in parallel under one time budget, with a short in-memory cache.

    A stop that is still being fetched (e.g. DPO hangs) is not requested again; later calls
    wait on the same request. Failures are logged once until the stop answers again.
    """

    def __init__(
        self,
        fetch: Callable[[str, datetime], StopBoard],
        ttl: timedelta = timedelta(seconds=20),
        timeout: float = 4.0,
    ):
        self._fetch = fetch
        self._ttl = ttl
        self._timeout = timeout
        self._cache: dict[str, tuple[datetime, StopBoard]] = {}
        self._names: dict[str, str] = {}
        self._in_flight: dict[str, Future] = {}
        self._failing: set[str] = set()
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=16, thread_name_prefix="dpo")

    def _mark_failing(self, code: str, message: str) -> None:
        with self._lock:
            first = code not in self._failing
            self._failing.add(code)
        if first:
            log.warning("DPO stop %s %s", code, message)

    def _run(self, code: str, now: datetime) -> StopBoard:
        try:
            board = self._fetch(code, now)
        except DpoError as exc:
            with self._lock:
                self._in_flight.pop(code, None)
            self._mark_failing(code, f"failed: {exc}")
            raise
        except BaseException:
            with self._lock:
                self._in_flight.pop(code, None)
            raise
        with self._lock:
            self._cache[code] = (now, board)
            self._names[code] = board.name
            self._in_flight.pop(code, None)
            recovered = code in self._failing
            self._failing.discard(code)
        if recovered:
            log.info("DPO stop %s is back", code)
        return board

    def known_name(self, code: str) -> str | None:
        """Stop name from the last successful fetch, for the settings page."""
        with self._lock:
            return self._names.get(code)

    def boards(self, codes: Sequence[str], now: datetime) -> dict[str, StopBoard | None]:
        result: dict[str, StopBoard | None] = {}
        futures: dict[str, Future] = {}
        with self._lock:
            for code in codes:
                cached = self._cache.get(code)
                if cached and now - cached[0] < self._ttl:
                    result[code] = cached[1]
                elif code in self._in_flight:
                    futures[code] = self._in_flight[code]
                elif code not in futures:
                    futures[code] = self._in_flight[code] = self._pool.submit(self._run, code, now)

        if futures:
            wait(futures.values(), timeout=self._timeout)
        for code, future in futures.items():
            if not future.done():
                self._mark_failing(code, f"did not answer within {self._timeout:.1f} s")
                result[code] = None
                continue
            try:
                result[code] = future.result()
            except DpoError:
                result[code] = None  # already logged in _run
        return result


@dataclass(frozen=True)
class DepartureRow:
    line: str
    headsign: str
    minutes: int
    time: str
    delay: int  # minutes, 0 when on time
    ts: int  # unix seconds of the real departure, for the page's countdown


@dataclass(frozen=True)
class DirectionView:
    name: str
    rows: tuple[DepartureRow, ...]
    tram_pos: float | None  # 0 = far away, 1 = at the stop; None = no departures


@dataclass(frozen=True)
class StopView:
    title: str
    failed: bool
    directions: tuple[DirectionView, ...]


@dataclass(frozen=True)
class DeparturesView:
    updated: str
    stops: tuple[StopView, ...]


def _headsign(text: str) -> str:
    return re.sub(r",\s*", ", ", text)


def build_departures_view(
    stops: tuple[Stop, ...], boards: Mapping[str, StopBoard | None], now: datetime
) -> DeparturesView:
    views = []
    for stop in stops:
        board = boards.get(stop.code)
        if board is None:
            views.append(StopView(title=stop.code, failed=True, directions=()))
            continue
        directions = []
        for direction in stop.directions:
            rows = []
            trips = sorted((t for t in board.trips if t.platform.upper() in direction.platforms), key=lambda t: t.realtime)
            for t in trips:
                minutes = math.floor((t.realtime - now).total_seconds() / 60)
                if minutes < 1:
                    continue  # too late to catch, like the old board
                delay = math.floor((t.realtime - t.scheduled).total_seconds() / 60 + 0.5)
                rows.append(DepartureRow(
                    line=t.line,
                    headsign=_headsign(t.headsign),
                    minutes=minutes,
                    time=format_time(t.realtime.astimezone(DPO_TZ)),
                    delay=max(delay, 0),
                    ts=int(t.realtime.timestamp()),
                ))
                if len(rows) == MAX_ROWS:
                    break
            tram_pos = 1 - min(rows[0].minutes, TRAM_SCALE_MIN) / TRAM_SCALE_MIN if rows else None
            directions.append(DirectionView(name=direction.name, rows=tuple(rows), tram_pos=tram_pos))
        views.append(StopView(title=board.name or stop.code, failed=False, directions=tuple(directions)))
    return DeparturesView(updated=format_time(now.astimezone(DPO_TZ)), stops=tuple(views))
