"""Spec 01 section 1 and spec 02 (AC-ING-*, AC-DB-*): ingest and storage behaviour."""
from __future__ import annotations

import json
import shutil
import sqlite3
from pathlib import Path

import pytest

from actiontrack import db, repository as repo
from conftest import NOTES, find, write_notes

TODAY = "2026-10-20"


def sql(path, query, args=()):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        return conn.execute(query, args).fetchall()
    finally:
        conn.close()


def items_of(path):
    conn = db.connect(path, create=False)
    try:
        return repo.fetch_items(conn)
    finally:
        conn.close()


@pytest.fixture
def notes_copy(tmp_path) -> Path:
    dst = tmp_path / "notes"
    shutil.copytree(NOTES, dst)
    return dst


def test_ac_ing_1_fixture_summary(run, tmp_path):
    code, out, err = run("--db", tmp_path / "a.db", "ingest", NOTES)
    assert code == 0
    assert "Ingested 33 files, skipped 2. 119 action items." in out
    skips = [l for l in err.splitlines() if l.startswith("skip:")]
    assert len(skips) == 2
    assert any("2026-09-09-notes-final-v2.md: empty file" in l for l in skips)
    assert any("scratch.md: not valid UTF-8 text" in l for l in skips)


def test_ac_ing_2_reingest_is_idempotent(run, tmp_path):
    db_path = tmp_path / "a.db"
    run("--db", db_path, "ingest", NOTES)
    before = [(i.id, i.file_name, i.line_no, i.task, i.group_id, i.superseded_by) for i in items_of(db_path)]
    code, out, _ = run("--db", db_path, "ingest", NOTES)
    after = [(i.id, i.file_name, i.line_no, i.task, i.group_id, i.superseded_by) for i in items_of(db_path)]
    assert code == 0 and before == after
    assert "Ingested 0 files, 33 files unchanged, skipped 2. 119 action items." in out


def test_ac_ing_3_edited_note_adds_exactly_one_item(run, tmp_path, notes_copy):
    db_path = tmp_path / "a.db"
    run("--db", db_path, "ingest", notes_copy)
    before = {(i.file_name, i.line_no, i.task): i.id for i in items_of(db_path)}
    target = notes_copy / "2026-10-13-quote-portal-weekly.md"
    target.write_text(target.read_text(encoding="utf-8") + "- [ ] Sam to add a brand new item\n", encoding="utf-8")
    code, out, _ = run("--db", db_path, "ingest", notes_copy)
    after = {(i.file_name, i.line_no, i.task): i.id for i in items_of(db_path)}
    assert code == 0 and "Ingested 1 file, 32 files unchanged" in out
    assert len(after) == len(before) + 1
    assert all(after[k] == v for k, v in before.items())          # IDs stable


def test_ac_ing_4_missing_folder(run, tmp_path):
    db_path = tmp_path / "never.db"
    code, _, err = run("--db", db_path, "ingest", tmp_path / "nope")
    assert code == 1 and err.startswith("error: folder not found:") and not db_path.exists()


def test_ac_ing_5_txt_and_other_extensions_ignored(fixture_db_path):
    names = {r["file_name"] for r in sql(fixture_db_path, "SELECT file_name FROM meetings")}
    assert "2026-09-19-offsite-draft.txt" not in names and len(names) == 33


def test_fr_ing_1_folder_without_md_files(run, tmp_path):
    folder = write_notes(tmp_path / "empty", {"readme.txt": "x"})
    code, out, _ = run("--db", tmp_path / "a.db", "ingest", folder)
    assert code == 0 and out.startswith("Ingested 0 files, skipped 0.")


def test_ac_err_3_one_corrupt_file_does_not_stop_the_rest(run, tmp_path):
    folder = write_notes(tmp_path / "n", {
        "2026-09-01-bad.md": b"\x00\x01\xff\xfe",
        "2026-09-02-good.md": "# Meeting: T\nDate: 2026-09-02\nAttendees: Sam Okafor\n\n- [ ] Sam to do it\n",
    })
    code, out, err = run("--db", tmp_path / "a.db", "ingest", folder)
    assert code == 0 and "Ingested 1 file, skipped 1. 1 action items." in out
    assert "skip: 2026-09-01-bad.md" in err


# ---- storage -----------------------------------------------------------------
def test_ac_db_1_row_counts(fixture_db_path):
    assert sql(fixture_db_path, "SELECT COUNT(*) c FROM meetings")[0]["c"] == 33
    assert sql(fixture_db_path, "SELECT COUNT(*) c FROM action_items")[0]["c"] == 119
    names = {r["full_name"] for r in sql(fixture_db_path, "SELECT full_name FROM people")}
    assert names == {"Priya Nair", "Priya Shah", "Rahul Mehta", "Rahul Verma", "Anita Desai",
                     "Sam Okafor", "Meera Iyer", "Karan Joshi", "Lena Fischer"}
    kinds = {r["source_kind"]: r["c"] for r in sql(
        fixture_db_path, "SELECT source_kind, COUNT(*) c FROM action_items GROUP BY source_kind")}
    assert kinds == {"checkbox": 117, "action_line": 1, "table_row": 1}


def test_ac_db_2_date_sources(fixture_db_path):
    src = {r["file_name"]: (r["date_source"], r["meeting_date"]) for r in sql(
        fixture_db_path, "SELECT file_name, date_source, meeting_date FROM meetings")}
    assert src["2026-09-16-standup.md"] == ("frontmatter", "2026-09-16")
    assert src["2026-09-09-qa-standup.md"] == ("body", "2026-09-09")
    assert src["2026-10-03-sales-pipeline.md"] == ("filename", "2026-10-03")
    assert src["untitled.md"] == ("none", None)


def test_ac_db_3_toggle_keeps_identity(run, tmp_path):
    folder = write_notes(tmp_path / "n", {
        "2026-09-02-a.md": "# Meeting: T\nDate: 2026-09-02\nAttendees: Sam Okafor\n\n- [ ] Sam to do it\n"})
    db_path = tmp_path / "a.db"
    run("--db", db_path, "ingest", folder)
    first = sql(db_path, "SELECT id, status FROM action_items")[0]
    (folder / "2026-09-02-a.md").write_text(
        "# Meeting: T\nDate: 2026-09-02\nAttendees: Sam Okafor\n\n- [x] Sam to do it\n", encoding="utf-8")
    run("--db", db_path, "ingest", folder)
    row = sql(db_path, "SELECT id, status, done_source, completed_at FROM action_items")[0]
    assert first["status"] == "open" and row["id"] == first["id"]
    assert (row["status"], row["done_source"], row["completed_at"]) == ("done", "note", "2026-09-02")


def test_ac_db_4_cli_done_survives_note_flipping_back(run, tmp_path):
    folder = write_notes(tmp_path / "n", {
        "2026-09-02-a.md": "# Meeting: T\nDate: 2026-09-02\nAttendees: Sam Okafor\n\n- [ ] Sam to do it\n"})
    db_path = tmp_path / "a.db"
    run("--db", db_path, "ingest", folder)
    assert run("--db", db_path, "--today", TODAY, "done", 1)[0] == 0
    (folder / "2026-09-02-a.md").write_text(
        "# Meeting: T\nDate: 2026-09-02\nAttendees: Sam Okafor\n\n- [ ] Sam to do it   \n- [ ] Sam to add\n",
        encoding="utf-8")
    run("--db", db_path, "ingest", folder)
    rows = sql(db_path, "SELECT status, done_source FROM action_items ORDER BY id")
    assert (rows[0]["status"], rows[0]["done_source"]) == ("done", "cli")


def test_ac_db_5_overdue_is_never_stored(fixture_db_path):
    for table in ("meetings", "people", "meeting_attendees", "action_items", "item_owners"):
        cols = [r["name"] for r in sql(fixture_db_path, f"PRAGMA table_info({table})")]
        assert not any("overdue" in c for c in cols)
    assert {r["status"] for r in sql(fixture_db_path, "SELECT DISTINCT status FROM action_items")} == {"open", "done"}


def test_ac_db_6_9_multiple_owners_and_owner_names(fixture_db_path, fixture_items):
    shared = find(fixture_items, "2026-09-18", "agree on the component API")
    assert [o.person_name for o in shared.owners] == ["Anita Desai", "Rahul Mehta"]
    names = {(r["file_name"], r["raw_text"]): json.loads(r["owner_names"]) for r in sql(
        fixture_db_path, "SELECT m.file_name, i.raw_text, i.owner_names FROM action_items i "
                         "JOIN meetings m ON m.id=i.meeting_id")}
    get = lambda f, frag: next(v for (ff, t), v in names.items() if f in ff and frag in t)
    assert get("2026-09-18", "agree on the component API") == ["Anita", "Rahul"]
    assert get("2026-09-29", "notify customers") == ["Priya N."]
    assert get("2026-09-10", "update the CRM notes") == ["Someone"]
    assert get("2026-09-18", "audit colour contrast") == ["anita"]
    assert get("2026-10-14", "send the final contract")  == ["Karan"]
    assert any(v == [] for v in names.values()) is False  # every fixture line names an owner


def test_ac_db_7_ingest_order_does_not_matter(run, tmp_path):
    """untitled.md first (roster empty), then the rest: owners re-derived against the full roster."""
    only = write_notes(tmp_path / "u", {"untitled.md": (NOTES / "untitled.md").read_bytes()})
    rest = tmp_path / "rest"
    shutil.copytree(NOTES, rest)
    (rest / "untitled.md").unlink()
    db_path = tmp_path / "a.db"
    run("--db", db_path, "ingest", only)
    first = items_of(db_path)
    assert [o.kind for i in first for o in i.owners] == ["unknown", "unknown"]       # AC-OWN-9 (alone)
    run("--db", db_path, "ingest", rest)
    chat = [i for i in items_of(db_path) if i.file_name == "untitled.md"]
    sam, priya = sorted(chat, key=lambda i: i.line_no)
    assert sam.owners[0].person_name == "Sam Okafor"                                   # AC-OWN-9 (after)
    assert priya.owners[0].kind == "ambiguous" and priya.owners[0].candidate_names == ["Priya Nair", "Priya Shah"]


def _canonical(items):
    key = {i.id: (i.file_name, i.line_no) for i in items}
    return sorted(
        (key[i.id], tuple((o.kind, o.person_name, tuple(o.candidate_names)) for o in i.owners), i.due_date,
         i.status, key.get(i.superseded_by), key.get(i.group_id)) for i in items)


def test_ac_dup_11_result_independent_of_ingest_order(run, tmp_path):
    files = sorted(p for p in NOTES.glob("*.md"))
    half_a, half_b = tmp_path / "a", tmp_path / "b"
    for k, p in enumerate(files):
        write_notes(half_a if k % 2 == 0 else half_b, {p.name: p.read_bytes()})
    d1, d2 = tmp_path / "ab.db", tmp_path / "ba.db"
    run("--db", d1, "ingest", half_a); run("--db", d1, "ingest", half_b)
    run("--db", d2, "ingest", half_b); run("--db", d2, "ingest", half_a)
    assert _canonical(items_of(d1)) == _canonical(items_of(d2))


def test_ac_db_8_linking_never_deletes_rows_and_keeps_references(fixture_db_path):
    rows = sql(fixture_db_path, "SELECT m.source_file, i.line_no, i.raw_text, i.group_id FROM action_items i "
                                "JOIN meetings m ON m.id=i.meeting_id")
    assert len(rows) == 119 and sum(1 for r in rows if r["group_id"] is not None) > 0
    assert all(r["source_file"] and r["line_no"] and r["raw_text"] for r in rows)


def test_fr_db_2_vanished_line_is_the_only_deletion(run, tmp_path):
    folder = write_notes(tmp_path / "n", {
        "2026-09-02-a.md": "# Meeting: T\nDate: 2026-09-02\nAttendees: Sam Okafor\n\n- [ ] Sam to do a\n- [ ] Sam to do b\n"})
    db_path = tmp_path / "a.db"
    run("--db", db_path, "ingest", folder)
    (folder / "2026-09-02-a.md").write_text(
        "# Meeting: T\nDate: 2026-09-02\nAttendees: Sam Okafor\n\n- [ ] Sam to do a\n", encoding="utf-8")
    run("--db", db_path, "ingest", folder)
    assert [r["raw_text"] for r in sql(db_path, "SELECT raw_text FROM action_items")] == ["Sam to do a"]


def test_fr_db_6_newer_schema_rejected(tmp_path):
    p = tmp_path / "new.db"
    conn = sqlite3.connect(p); conn.execute("PRAGMA user_version=99"); conn.commit(); conn.close()
    from actiontrack.errors import RuntimeFailure
    with pytest.raises(RuntimeFailure, match="newer version"):
        db.connect(p, create=False)


def test_notes_folder_is_never_modified(fixture_db_path):
    """Guard for the read-only fixture rule: no stray files appear in notes/."""
    assert sorted(p.name for p in NOTES.iterdir())[:2] == ["2026-09-01-quote-portal-kickoff.md", "2026-09-02-standup.md"]
    assert len(list(NOTES.iterdir())) == 36
