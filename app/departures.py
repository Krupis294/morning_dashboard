"""Fetch DPO departures for the configured stops and shape them for the page."""

import logging
import threading
from collections.abc import Callable, Sequence
from concurrent.futures import Future, ThreadPoolExecutor, wait
from datetime import datetime, timedelta

from app.dpo import DpoError, StopBoard

log = logging.getLogger(__name__)


class DepartureService:
    """Fetches several stops in parallel under one time budget, with a short in-memory cache."""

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
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="dpo")

    def _fetch_and_store(self, code: str, now: datetime) -> StopBoard:
        board = self._fetch(code, now)
        with self._lock:
            self._cache[code] = (now, board)
        return board

    def boards(self, codes: Sequence[str], now: datetime) -> dict[str, StopBoard | None]:
        result: dict[str, StopBoard | None] = {}
        futures: dict[str, Future] = {}
        with self._lock:
            for code in codes:
                cached = self._cache.get(code)
                if cached and now - cached[0] < self._ttl:
                    result[code] = cached[1]
        for code in codes:
            if code not in result and code not in futures:
                futures[code] = self._pool.submit(self._fetch_and_store, code, now)

        if futures:
            wait(futures.values(), timeout=self._timeout)
        for code, future in futures.items():
            if not future.done():
                log.warning("DPO stop %s did not answer within %.1f s", code, self._timeout)
                result[code] = None
                continue
            try:
                result[code] = future.result()
            except DpoError as exc:
                log.warning("DPO stop %s failed: %s", code, exc)
                result[code] = None
        return result
