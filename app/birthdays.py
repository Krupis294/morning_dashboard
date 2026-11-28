"""The user's birthday list (one JSON file on the server) and who celebrates next."""

import calendar
import fcntl
import hashlib
import json
import logging
import os
import re
import secrets
import tempfile
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from app.models import Birthday

log = logging.getLogger(__name__)

ERR_NAME = "Zadej jméno, nejvýš 60 znaků."
ERR_DATE = "Vyber platný den a měsíc."
ERR_YEAR = "Zadej rok od 1900 do {year}, nebo ho nech prázdný."
ERR_NO_SUCH_DAY = "Takové datum v roce {year} nebylo."
ERR_FUTURE = "Datum narození je v budoucnu."

MAX_NAME = 60
_FIELDS = ("name", "day", "month", "year")
_FIELD_RE = re.compile(r"^bday-(\d+)-(id|name|day|month|year)$")
_ID_RE = re.compile(r"^[0-9a-f]{8}$")
_YEAR_RE = re.compile(r"^\d{4}$")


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
    if year is not None and not (_is_int(year) and 1900 <= year < 9999):  # the next birthday needs year + 1
        return None
    try:
        date(2000, month, day)  # a leap year, so 29 February passes
        if year is not None:
            date(year, month, day)
    except (ValueError, OverflowError):
        return None
    return Birthday(name=name.strip(), day=day, month=month, year=year)


def _derived_id(b: Birthday, index: int, taken: set[str]) -> str:
    """The same file read twice (say, by two open pages) gives the same ids."""
    attempt = 0
    while True:
        seed = f"{b.name}|{b.day}|{b.month}|{b.year}|{index}" + (f"|{attempt}" if attempt else "")
        new = hashlib.sha1(seed.encode()).hexdigest()[:8]
        if new not in taken:
            return new
        attempt += 1


def birthdays_from_json(data) -> tuple[Birthday, ...]:
    """Valid entries of a JSON list; each keeps its id, or gets one derived from content and position."""
    if not isinstance(data, list):
        return ()
    parsed = [(i, raw, b) for i, raw in enumerate(data) if (b := _from_json(raw)) is not None]
    taken: set[str] = set()
    kept: dict[int, str] = {}
    for i, raw, _ in parsed:
        raw_id = raw.get("id")
        if isinstance(raw_id, str) and _ID_RE.match(raw_id) and raw_id not in taken:
            taken.add(raw_id)
            kept[i] = raw_id
    result = []
    for i, _, b in parsed:
        new = kept.get(i) or _derived_id(b, i, taken)
        taken.add(new)
        result.append(Birthday(b.name, b.day, b.month, b.year, new))
    return tuple(result)


def birthdays_to_json(items: Iterable[Birthday]) -> list[dict]:
    """Someone without an id (not saved yet) gets a fresh random one."""
    items = list(items)
    taken = {b.id for b in items if b.id}
    data = []
    for b in items:
        new = b.id
        while not new:
            new = secrets.token_hex(4)
            new = "" if new in taken else new
        taken.add(new)
        data.append({"id": new, "name": b.name, "day": b.day, "month": b.month, "year": b.year})
    return data


def read_birthdays(path: Path) -> tuple[Birthday, ...] | None:
    """() when there is no file yet, None when there is one that cannot be read."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return ()
    except (OSError, ValueError, RecursionError) as exc:
        log.warning("Cannot read %s: %s", path, exc)
        return None
    if not isinstance(data, list):
        log.warning("Cannot read %s: expected a list", path)
        return None
    return birthdays_from_json(data)


def load_birthdays(path: Path) -> tuple[Birthday, ...]:
    """For showing the list: an unreadable file shows as empty instead of breaking the page."""
    return read_birthdays(path) or ()


def save_birthdays(path: Path, items: Iterable[Birthday]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = birthdays_to_json(sorted(items, key=lambda b: (b.month, b.day, b.name)))
    # A temp file of its own, so two writers never share one.
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=path.name, suffix=".tmp",
                                     delete=False) as tmp:
        tmp.write(json.dumps(data, ensure_ascii=False, indent=2))
    os.replace(tmp.name, path)


@contextmanager
def birthdays_lock(path: Path) -> Iterator[None]:
    """Hold while reading, merging and writing the list, so saves from any process run one at a time."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.with_name(path.name + ".lock"), "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def birthdays_form_values(form: Mapping[str, str]) -> list[dict]:
    """Group bday-* form fields into rows by index, sorted numerically, keeping the raw text."""
    rows: dict[int, dict] = {}
    for key, value in form.items():
        if m := _FIELD_RE.match(key):
            rows.setdefault(int(m[1]), {})[m[2]] = value
    return [{"key": str(i), **{f: row.get(f, "") for f in ("id", *_FIELDS)}} for i, row in sorted(rows.items())]


def birthdays_to_values(items: Iterable[Birthday]) -> list[dict]:
    return [
        {"key": str(i), "id": b.id, "name": b.name, "day": str(b.day), "month": str(b.month),
         "year": "" if b.year is None else str(b.year)}
        for i, b in enumerate(items)
    ]


def _parse_row(row: dict, today: date) -> tuple[Birthday | None, dict[str, str]]:
    prefix = f"bday-{row['key']}"
    errors: dict[str, str] = {}
    name = row["name"].strip()
    if not name or len(name) > MAX_NAME:
        errors[f"{prefix}-name"] = ERR_NAME
    try:
        day, month = int(row["day"]), int(row["month"])
        date(2000, month, day)  # a leap year, so 29 February passes
    except ValueError:
        errors[f"{prefix}-date"] = ERR_DATE
        day = month = None
    raw_year = row["year"].strip()
    year = None
    if raw_year:
        if not _YEAR_RE.match(raw_year) or not 1900 <= int(raw_year) <= today.year:
            errors[f"{prefix}-year"] = ERR_YEAR.format(year=today.year)
        else:
            year = int(raw_year)
    if year is not None and day is not None:
        try:
            if date(year, month, day) > today:
                errors[f"{prefix}-year"] = ERR_FUTURE
        except ValueError:
            errors[f"{prefix}-date"] = ERR_NO_SUCH_DAY.format(year=year)
    if errors:
        return None, errors
    return Birthday(name=name, day=day, month=month, year=year, id=row["id"].strip()), {}


def parse_birthdays_form(form: Mapping[str, str], today: date) -> tuple[tuple[Birthday, ...] | None, dict[str, str]]:
    items: list[Birthday] = []
    errors: dict[str, str] = {}
    for row in birthdays_form_values(form):
        if not any(row[f].strip() for f in _FIELDS):
            continue  # an empty row the user did not fill in
        birthday, row_errors = _parse_row(row, today)
        errors.update(row_errors)
        if birthday is not None:
            items.append(birthday)
    if errors:
        return None, errors
    return tuple(items), {}
