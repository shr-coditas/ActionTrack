"""Spec 01 sections 2 and 3 (AC-LST-*, AC-DON-*) through the real CLI entry point."""
from __future__ import annotations

import re
from datetime import date

import pytest

from actiontrack import db, repository as repo
from actiontrack.queries import status_of
from conftest import find

D = date.fromisoformat


def rows(out: str):
    """Parse the printed table into (id:int, superseded:bool, columns dict)."""
    lines = [l for l in out.splitlines() if l.strip()]
    header = lines[0]
    assert header.startswith("ID"), out
    cols = {name: header.index(name) for name in ("ID", "STATUS", "OWNER", "DUE", "TASK", "SOURCE")}
    result = []
    for line in lines[1:]:
        if not re.match(r"^\d+\*?\s+(open|overdue|done)\s", line):
            continue
        def cell(a, b=None):
            return line[cols[a]: cols[b] if b else None].strip()
        raw_id = cell("ID", "STATUS")
        result.append((int(raw_id.rstrip("*")), raw_id.endswith("*"),
                       {"status": cell("STATUS", "OWNER"), "owner": cell("OWNER", "DUE"),
                        "due": cell("DUE", "TASK"), "source": cell("SOURCE")}))
    return result


@pytest.fixture
def dbp(db_copy):
    return db_copy


def by_id(items):
    return {i.id: i for i in items}


def test_ac_lst_1_overdue_filter(run, dbp, fixture_items):
    code, out, _ = run("--db", dbp, "--today", "2026-10-01", "list", "--status", "overdue")
    got = rows(out)
    assert code == 0 and got
    ids = by_id(fixture_items)
    assert all(r[2]["status"] == "overdue" for r in got)
    assert all(ids[r[0]].status == "open" and ids[r[0]].due_date < D("2026-10-01") for r in got)
    wire = find(fixture_items, "2026-09-22", "wireframes")
    assert wire.id in [r[0] for r in got]
    assert not any(r[1] for r in got)                      # superseded hidden by default


def test_fr_lst_status_categories_do_not_overlap(run, dbp, fixture_items):
    today = D("2026-10-20")
    seen = {}
    for status in ("open", "overdue", "done"):
        code, out, _ = run("--db", dbp, "--today", "2026-10-20", "list", "--status", status)
        assert code == 0
        seen[status] = {r[0] for r in rows(out)}
    assert not (seen["open"] & seen["overdue"]) and not (seen["open"] & seen["done"])
    ids = by_id(fixture_items)
    assert all(status_of(ids[i], today) == "open" for i in seen["open"])
    assert all(ids[i].due_date is None or ids[i].due_date >= today for i in seen["open"])


def test_ac_lst_2_owner_full_name(run, dbp, fixture_items):
    code, out, _ = run("--db", dbp, "--today", TODAY, "list", "--owner", "Priya Nair", "--show-duplicates")
    ids = by_id(fixture_items)
    got = rows(out)
    assert code == 0 and got
    for i, _, _ in got:
        assert "Priya Nair" in [o.person_name for o in ids[i].owners]
        assert "Priya Shah" not in [o.person_name for o in ids[i].owners]
    quote = find(fixture_items, "2026-09-01", "revised quote")
    assert quote.id in [r[0] for r in got]


TODAY = "2026-10-20"


def test_ac_lst_3_first_name_includes_ambiguous(run, dbp, fixture_items):
    code, out, _ = run("--db", dbp, "--today", TODAY, "list", "--owner", "priya")
    amb = find(fixture_items, "2026-09-17", "sign off the cutover")
    row = next(r for r in rows(out) if r[0] == amb.id)
    assert row[2]["owner"] == "Priya (ambiguous: Nair/Shah)"
    shown = {r[0] for r in rows(out)}
    ids = by_id(fixture_items)
    assert all(any(o.first_name == "Priya" or o.kind == "ambiguous" for o in ids[i].owners) for i in shown)
    assert find(fixture_items, "2026-10-14", "one-pager").id in shown


def test_ac_lst_4_due_before_is_strict_and_excludes_undated(run, dbp, fixture_items):
    code, out, _ = run("--db", dbp, "--today", TODAY, "list", "--due-before", "2026-09-10", "--show-duplicates")
    ids = by_id(fixture_items)
    got = rows(out)
    assert code == 0 and got
    assert all(ids[i].due_date is not None and ids[i].due_date < D("2026-09-10") for i, _, _ in got)
    boundary = find(fixture_items, "2026-09-03", "export last quarter")     # due exactly 2026-09-10
    assert boundary.due_date == D("2026-09-10") and boundary.id not in [r[0] for r in got]


def test_ac_lst_5_invalid_values_exit_2(run, dbp):
    assert run("--db", dbp, "list", "--status", "pending")[0] == 2
    code, _, err = run("--db", dbp, "list", "--due-before", "10/05/2026")
    assert code == 2 and "invalid date" in err and "YYYY-MM-DD" in err


def test_ac_lst_6_duplicates_hidden_then_shown(run, dbp, fixture_items):
    _, out, _ = run("--db", dbp, "--today", TODAY, "list")
    superseded = sum(1 for i in fixture_items if i.superseded_by is not None)
    assert superseded > 0
    assert f"{119 - superseded} items (+{superseded} earlier mentions hidden)" in out
    assert not any(r[1] for r in rows(out))
    _, out2, _ = run("--db", dbp, "--today", TODAY, "list", "--show-duplicates")
    got = rows(out2)
    assert len(got) == 119 and sum(1 for r in got if r[1]) == superseded     # AC-DUP-12
    assert "* = earlier mention" in out2


def test_ac_lst_7_shared_item_for_both_owners(run, dbp, fixture_items):
    shared = find(fixture_items, "2026-09-18", "agree on the component API")
    for who in ("Rahul Mehta", "Anita"):
        _, out, _ = run("--db", dbp, "--today", TODAY, "list", "--owner", who)
        row = next(r for r in rows(out) if r[0] == shared.id)
        assert row[2]["owner"] == "Anita Desai, Rahul Mehta"


def test_fr_lst_display_forms_and_sorting(run, dbp, fixture_items):
    _, out, _ = run("--db", dbp, "--today", TODAY, "list")
    got = rows(out)
    owners = {r[2]["owner"] for r in got}
    assert "(everyone)" in owners and "(unassigned)" in owners
    dues = [r[2]["due"] for r in got]
    dated = [d for d in dues if re.match(r"\d{4}-", d)]
    assert dated == sorted(dated)                                          # FR-LST-4
    assert dues.index("-") > max(i for i, d in enumerate(dues) if re.match(r"\d{4}-", d)) or "-" in dues
    mid = find(fixture_items, "2026-09-30-q4", "on-call rotation")
    assert next(r for r in got if r[0] == mid.id)[2]["due"] == "[mid-October]"


def test_fr_lst_6_no_matches(run, dbp):
    code, out, _ = run("--db", dbp, "list", "--owner", "Nobody Here")
    assert code == 0 and out.strip() == "No items found."


def test_fr_global_2_missing_db_is_not_created(run, tmp_path):
    missing = tmp_path / "missing.db"
    for cmd in (("list",), ("done", "1"), ("followup", "Sam")):
        code, _, err = run("--db", missing, *cmd)
        assert code == 1 and "run \"actiontrack ingest <folder>\" first" in err
    assert not missing.exists()


def test_db_path_from_environment(run, db_copy, monkeypatch):
    monkeypatch.setenv("ACTIONTRACK_DB", str(db_copy))
    code, out, _ = run("--today", TODAY, "list", "--owner", "Sam Okafor")
    assert code == 0 and "Sam Okafor" in out


# ---- done ---------------------------------------------------------------------
def current_items(path):
    conn = db.connect(path, create=False)
    try:
        return by_id(repo.fetch_items(conn))
    finally:
        conn.close()


def test_ac_don_1_mark_done_moves_between_filters(run, dbp, fixture_items):
    target = find(fixture_items, "2026-10-14", "one-pager")
    assert target.status == "open" and target.superseded_by is None
    code, out, _ = run("--db", dbp, "--today", TODAY, "done", target.id)
    assert code == 0 and out.strip() == f"Marked #{target.id} done: Priya Nair – prepare the renewal one-pager"
    _, done_out, _ = run("--db", dbp, "--today", TODAY, "list", "--status", "done")
    assert target.id in [r[0] for r in rows(done_out)]
    for status in ("open", "overdue"):
        _, o, _ = run("--db", dbp, "--today", TODAY, "list", "--status", status)
        assert target.id not in [r[0] for r in rows(o)]
    row = current_items(dbp)[target.id]
    assert row.status == "done"


def test_ac_don_2_idempotent(run, dbp, fixture_items):
    target = find(fixture_items, "2026-10-14", "one-pager")
    assert run("--db", dbp, "--today", TODAY, "done", target.id)[0] == 0
    code, out, _ = run("--db", dbp, "--today", TODAY, "done", target.id)
    assert code == 0 and out.strip() == f"#{target.id} is already done."


def test_ac_don_3_survives_reingest(run, dbp, notes_dir, fixture_items):
    target = find(fixture_items, "2026-10-14", "one-pager")
    run("--db", dbp, "--today", TODAY, "done", target.id)
    assert run("--db", dbp, "ingest", notes_dir)[0] == 0
    assert current_items(dbp)[target.id].status == "done"


def test_ac_don_4_unknown_and_invalid_id(run, dbp):
    code, _, err = run("--db", dbp, "done", 99999)
    assert code == 1 and err.strip() == "error: no item with id 99999"
    assert run("--db", dbp, "done", "abc")[0] == 2


def test_fr_don_2_superseded_id_closes_the_current_item(run, dbp, fixture_items):
    old = find(fixture_items, "2026-09-28", "one-pager")
    cur = find(fixture_items, "2026-10-14", "one-pager")
    assert old.superseded_by == cur.id
    code, out, _ = run("--db", dbp, "--today", TODAY, "done", old.id)
    assert code == 0 and f"Marked #{cur.id} done (#{old.id} was an earlier mention" in out
    items = current_items(dbp)
    assert items[cur.id].status == "done" and items[old.id].status == "open"     # nothing rewritten, only current


def test_fr_don_4_notes_are_not_modified(run, dbp, notes_dir, fixture_items):
    before = {p.name: p.read_bytes() for p in notes_dir.iterdir()}
    run("--db", dbp, "--today", TODAY, "done", fixture_items[0].id)
    assert before == {p.name: p.read_bytes() for p in notes_dir.iterdir()}
