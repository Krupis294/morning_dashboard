"""The user's birthday list (one JSON file on the server) and who celebrates next."""

import calendar
import json
import logging
import os
import re
from collections.abc import Iterable, Mapping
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
_FIELD_RE = re.compile(r"^bday-(\d+)-(name|day|month|year)$")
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


def load_birthdays(path: Path) -> tuple[Birthday, ...]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return ()
    except (OSError, ValueError, RecursionError) as exc:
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


def birthdays_form_values(form: Mapping[str, str]) -> list[dict]:
    """Group bday-* form fields into rows by index, sorted numerically, keeping the raw text."""
    rows: dict[int, dict] = {}
    for key, value in form.items():
        if m := _FIELD_RE.match(key):
            rows.setdefault(int(m[1]), {})[m[2]] = value
    return [{"key": str(i), **{f: row.get(f, "") for f in _FIELDS}} for i, row in sorted(rows.items())]


def birthdays_to_values(items: Iterable[Birthday]) -> list[dict]:
    return [
        {"key": str(i), "name": b.name, "day": str(b.day), "month": str(b.month),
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
    return Birthday(name=name, day=day, month=month, year=year), {}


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
