"""The user's birthday list (one JSON file on the server) and who celebrates next."""

import calendar
import json
import logging
import os
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from app.models import Birthday

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Upcoming:
    birthday: Birthday
    on: date  # the next celebration, today included
    age: int | None  # how old they turn on that day, when the year is known
    days: int  # 0 = today


def _celebrated_on(b: Birthday, year: int) -> date:
    """Leap-day birthdays are celebrated on 28 February in common years."""
    if (b.month, b.day) == (2, 29) and not calendar.isleap(year):
        return date(year, 2, 28)
    return date(year, b.month, b.day)


def next_occurrence(b: Birthday, today: date) -> date:
    year = today.year
    if _celebrated_on(b, year) < today:
        year += 1
    if b.year is not None:
        year = max(year, b.year + 1)  # never a "0th birthday"
    return _celebrated_on(b, year)


def upcoming(items: Iterable[Birthday], today: date) -> tuple[Upcoming, ...]:
    result = []
    for b in items:
        on = next_occurrence(b, today)
        result.append(Upcoming(b, on, on.year - b.year if b.year is not None else None, (on - today).days))
    return tuple(sorted(result, key=lambda u: (u.days, u.birthday.name)))


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _from_json(raw) -> Birthday | None:
    """A hand-edited entry that does not make sense is skipped, not fatal."""
    if not isinstance(raw, dict):
        return None
    name, day, month, year = raw.get("name"), raw.get("day"), raw.get("month"), raw.get("year")
    if not (isinstance(name, str) and name.strip() and _is_int(day) and _is_int(month)):
        return None
    if year is not None and not (_is_int(year) and 1900 <= year <= 9999):
        return None
    try:
        date(2000, month, day)  # a leap year, so 29 February passes
        if year is not None:
            date(year, month, day)
    except ValueError:
        return None
    return Birthday(name=name.strip(), day=day, month=month, year=year)


def load_birthdays(path: Path) -> tuple[Birthday, ...]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return ()
    except (OSError, ValueError) as exc:
        log.warning("Cannot read %s: %s", path, exc)
        return ()
    if not isinstance(data, list):
        log.warning("Cannot read %s: expected a list", path)
        return ()
    return tuple(b for raw in data if (b := _from_json(raw)) is not None)


def save_birthdays(path: Path, items: Iterable[Birthday]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = [
        {"name": b.name, "day": b.day, "month": b.month, "year": b.year}
        for b in sorted(items, key=lambda b: (b.month, b.day, b.name))
    ]
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
