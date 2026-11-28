from app.birthday_merge import NOTE_DELETED, NOTE_EDITED, base_json, merge, parse_base
from app.models import Birthday


def b(id: str, name: str = "Petr", day: int = 29, month: int = 11, year: int | None = None) -> Birthday:
    return Birthday(name, day, month, year, id)


P = b("aaaaaaaa")


def rows(m):
    return [(x.id, x.name, x.year) for x in m.items]


def test_i_added():
    m = merge([], [b("", "Eva", 1, 1)], [])
    assert rows(m) == [("", "Eva", None)] and m.notes == (None,)


def test_other_added():
    assert rows(merge([], [], [b("bbbbbbbb", "Jan")])) == [("bbbbbbbb", "Jan", None)]


def test_unchanged():
    assert rows(merge([P], [P], [P])) == [("aaaaaaaa", "Petr", None)]


def test_only_i_changed():
    assert rows(merge([P], [b("aaaaaaaa", year=1996)], [P])) == [("aaaaaaaa", "Petr", 1996)]


def test_only_other_changed():
    assert rows(merge([P], [P], [b("aaaaaaaa", "Petr Novák")])) == [("aaaaaaaa", "Petr Novák", None)]


def test_both_same_change():
    m = merge([P], [b("aaaaaaaa", year=1996)], [b("aaaaaaaa", year=1996)])
    assert rows(m) == [("aaaaaaaa", "Petr", 1996)] and not m.has_conflicts


def test_both_changed_differently():
    m = merge([P], [b("aaaaaaaa", year=1996)], [b("aaaaaaaa", "Petr Novák")])
    assert rows(m) == [("aaaaaaaa", "Petr", 1996)]
    assert m.notes == ("Mezitím ho někdo změnil na: Petr Novák, 29. 11.",)


def test_note_with_year():
    m = merge([P], [b("aaaaaaaa", year=1995)], [b("aaaaaaaa", year=1996)])
    assert m.notes == ("Mezitím ho někdo změnil na: Petr, 29. 11. 1996.",)


def test_i_deleted():
    assert rows(merge([P], [], [P])) == []


def test_i_deleted_other_changed():
    m = merge([P], [], [b("aaaaaaaa", "Petr Novák")])
    assert rows(m) == [("aaaaaaaa", "Petr Novák", None)] and m.notes == (NOTE_EDITED,)


def test_both_deleted():
    assert rows(merge([P], [], [])) == []


def test_other_deleted():
    assert rows(merge([P], [P], [])) == []


def test_i_changed_other_deleted():
    m = merge([P], [b("aaaaaaaa", year=1996)], [])
    assert rows(m) == [("", "Petr", 1996)] and m.notes == (NOTE_DELETED,)


def test_same_addition_once():
    assert rows(merge([], [b("", "Eva", 1, 1)], [b("cccccccc", "Eva", 1, 1)])) == [("cccccccc", "Eva", None)]


def test_unknown_id_is_new():
    assert rows(merge([], [b("deadbeef", "Eva", 1, 1)], [])) == [("", "Eva", None)]


def test_sorted_by_date():
    m = merge([], [b("", "Zora", 2, 1), b("", "Adam", 31, 12)], [b("bbbbbbbb", "Eva", 1, 1)])
    assert [x.name for x in m.items] == ["Eva", "Zora", "Adam"]


def test_has_conflicts():
    assert not merge([P], [P], [P]).has_conflicts
    assert merge([P], [], [b("aaaaaaaa", "Petr Novák")]).has_conflicts


def test_base_json_roundtrip():
    items = (P, b("bbbbbbbb", "Jana", 2, 12, 1990))
    parsed = parse_base(base_json(items))
    assert parsed == items and [x.id for x in parsed] == ["aaaaaaaa", "bbbbbbbb"]


def test_parse_base_rejects_garbage():
    assert [parse_base(raw) for raw in (None, "", "{", "5", "{}")] == [None] * 5
