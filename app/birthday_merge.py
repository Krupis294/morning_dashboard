"""Merge two people's edits of the birthday list.

The form carries the list as it was when the page was shown (base). On save, the
server compares base, the submitted list (mine) and the file now (theirs) person by
person, and keeps only what this person actually changed.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass, replace

from app.birthdays import birthdays_from_json, birthdays_to_json
from app.models import Birthday

CONFLICT_MESSAGE = "Mezitím seznam upravil někdo jiný. Zkontroluj označené řádky a ulož znovu."
NOTE_CHANGED = "Mezitím ho někdo změnil na: {who}"  # who ends with a full stop: "Jana, 2. 12."
NOTE_DELETED = "Mezitím ho někdo smazal. Uložením ho vrátíš."
NOTE_EDITED = "Mezitím ho někdo upravil. Jestli ho chceš smazat, odeber ho."


@dataclass(frozen=True)
class Merged:
    items: tuple[Birthday, ...]  # what to save, or, with conflicts, what to show for review
    notes: tuple[str | None, ...]  # one per item; a note marks a conflict

    @property
    def has_conflicts(self) -> bool:
        return any(self.notes)


def _who(b: Birthday) -> str:
    return f"{b.name}, {b.day}. {b.month}." + (f" {b.year}." if b.year is not None else "")


def merge(base: Sequence[Birthday], mine: Sequence[Birthday], theirs: Sequence[Birthday]) -> Merged:
    base_by = {b.id: b for b in base}
    theirs_by = {b.id: b for b in theirs}
    mine_by: dict[str, Birthday] = {}
    added: list[Birthday] = []
    for b in mine:
        if b.id in base_by and b.id not in mine_by:
            mine_by[b.id] = b
        else:  # new, or an id the page could not have shown: treat as a new person
            added.append(replace(b, id=""))

    out: list[tuple[Birthday, str | None]] = []
    for id_, orig in base_by.items():
        my, their = mine_by.get(id_), theirs_by.get(id_)
        if my is None and their is None:
            continue  # deleted by both
        if my is None:  # I deleted
            if their != orig:
                out.append((their, NOTE_EDITED))
        elif their is None:  # the other person deleted
            if my != orig:
                out.append((replace(my, id=""), NOTE_DELETED))
        elif my == orig or my == their:
            out.append((their, None))
        elif their == orig:
            out.append((my, None))
        else:
            out.append((my, NOTE_CHANGED.format(who=_who(their))))

    their_new = [b for b in theirs if b.id not in base_by]
    out.extend((b, None) for b in their_new)
    out.extend((b, None) for b in added if b not in their_new)  # the same person added by both at once
    out.sort(key=lambda pair: (pair[0].month, pair[0].day, pair[0].name))
    return Merged(tuple(b for b, _ in out), tuple(note for _, note in out))


def base_json(items: Sequence[Birthday]) -> str:
    return json.dumps(birthdays_to_json(items), ensure_ascii=False)


def parse_base(raw: str | None) -> tuple[Birthday, ...] | None:
    """None when the form has no usable base (a page opened before this feature, or tampered with)."""
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):
        return None
    if not isinstance(data, list):
        return None
    return birthdays_from_json(data)
