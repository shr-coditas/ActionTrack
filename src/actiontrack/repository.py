"""All SQL lives here (specs/02, specs/08). Always parameterised."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import date, datetime

from .models import Item, OwnerEntry, OwnerView, ParsedItem, ParsedNote, Person


def _d(s: str | None) -> date | None:
    return date.fromisoformat(s) if s else None


def _iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def item_key(kind: str, raw_text: str, occurrence: int) -> str:
    """Stable identity of a line within a file; checkbox state is excluded (02 item_key)."""
    norm = re.sub(r"\s+", " ", raw_text.strip().lower())
    return hashlib.sha1(f"{kind}|{norm}#{occurrence}".encode("utf-8")).hexdigest()


# --- meetings / people -------------------------------------------------------
def get_meeting_hash(conn: sqlite3.Connection, source_file: str) -> str | None:
    row = conn.execute("SELECT content_hash FROM meetings WHERE source_file=?", (source_file,)).fetchone()
    return row["content_hash"] if row else None


def _upsert_person(conn: sqlite3.Connection, full_name: str) -> int:
    row = conn.execute("SELECT id FROM people WHERE full_name=?", (full_name,)).fetchone()
    if row:
        return row["id"]
    parts = full_name.split()
    cur = conn.execute("INSERT INTO people(full_name, first_name, last_name) VALUES (?,?,?)",
                       (full_name, parts[0], " ".join(parts[1:])))
    return cur.lastrowid


def store_note(conn: sqlite3.Connection, source_file: str, file_name: str, content_hash: str,
               note: ParsedNote) -> int:
    """Upsert one meeting with attendees and items (FR-DB-2/3). Caller owns the transaction."""
    row = conn.execute("SELECT id FROM meetings WHERE source_file=?", (source_file,)).fetchone()
    vals = (file_name, content_hash, note.title, _iso(note.meeting_date), note.date_source,
            1 if note.attendees else 0, datetime.now().isoformat(timespec="seconds"))
    if row:
        meeting_id = row["id"]
        conn.execute("UPDATE meetings SET file_name=?, content_hash=?, title=?, meeting_date=?, "
                     "date_source=?, has_attendees=?, ingested_at=? WHERE id=?", (*vals, meeting_id))
    else:
        cur = conn.execute("INSERT INTO meetings(file_name, content_hash, title, meeting_date, "
                           "date_source, has_attendees, ingested_at, source_file) VALUES (?,?,?,?,?,?,?,?)",
                           (*vals, source_file))
        meeting_id = cur.lastrowid

    conn.execute("DELETE FROM meeting_attendees WHERE meeting_id=?", (meeting_id,))
    for name in note.attendees:
        conn.execute("INSERT OR IGNORE INTO meeting_attendees(meeting_id, person_id) VALUES (?,?)",
                     (meeting_id, _upsert_person(conn, name)))
    _sync_items(conn, meeting_id, note)
    return meeting_id


def _sync_items(conn: sqlite3.Connection, meeting_id: int, note: ParsedNote) -> None:
    existing = {r["item_key"]: r for r in conn.execute(
        "SELECT id, item_key, status, done_source FROM action_items WHERE meeting_id=?", (meeting_id,))}
    seen: dict[str, int] = {}
    keep: set[str] = set()
    for it in note.items:
        norm = re.sub(r"\s+", " ", it.raw_text.strip().lower())
        n = seen.get((it.source_kind, norm), 0)
        seen[(it.source_kind, norm)] = n + 1
        key = item_key(it.source_kind, it.raw_text, n)
        keep.add(key)
        _write_item(conn, meeting_id, key, it, existing.get(key), note.meeting_date)
    for key, row in existing.items():
        if key not in keep:  # FR-DB-2: the only deletion path (FR-DB-8)
            conn.execute("DELETE FROM action_items WHERE id=?", (row["id"],))


def _write_item(conn, meeting_id: int, key: str, it: ParsedItem, old, meeting_date: date | None) -> None:
    owner_names = json.dumps(it.owner_names, ensure_ascii=False)
    if old is None:
        status, src, completed = ("done", "note", _iso(meeting_date)) if it.done else ("open", None, None)
        conn.execute(
            "INSERT INTO action_items(meeting_id, item_key, source_kind, line_no, raw_text, owner_names, "
            "task, due_raw, due_date, status, done_source, completed_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (meeting_id, key, it.source_kind, it.line_no, it.raw_text, owner_names, it.task, it.due_raw,
             _iso(it.due_date), status, src, completed))
        return
    if old["done_source"] == "cli":  # FR-DB-3: a CLI completion is never undone by the note
        status, src, completed = None, None, None
    elif it.done:
        status, src, completed = "done", "note", _iso(meeting_date)
    else:
        status, src, completed = "open", None, None
    sets = "source_kind=?, line_no=?, raw_text=?, owner_names=?, task=?, due_raw=?, due_date=?"
    args: list = [it.source_kind, it.line_no, it.raw_text, owner_names, it.task, it.due_raw, _iso(it.due_date)]
    if status is not None:
        sets += ", status=?, done_source=?, completed_at=?"
        args += [status, src, completed]
    conn.execute(f"UPDATE action_items SET {sets} WHERE id=?", (*args, old["id"]))


# --- derived data ------------------------------------------------------------
def all_people(conn: sqlite3.Connection) -> list[Person]:
    return [Person(r["id"], r["full_name"], r["first_name"], r["last_name"])
            for r in conn.execute("SELECT * FROM people ORDER BY id")]


def attendees_by_meeting(conn: sqlite3.Connection) -> dict[int, list[int]]:
    out: dict[int, list[int]] = {}
    for r in conn.execute("SELECT meeting_id, person_id FROM meeting_attendees"):
        out.setdefault(r["meeting_id"], []).append(r["person_id"])
    return out


def items_for_resolution(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT i.id, i.meeting_id, i.line_no, i.owner_names, i.task, m.file_name, m.meeting_date "
        "FROM action_items i JOIN meetings m ON m.id=i.meeting_id ORDER BY i.id").fetchall()


def replace_item_owners(conn: sqlite3.Connection, item_id: int, entries: list[OwnerEntry]) -> None:
    conn.execute("DELETE FROM item_owners WHERE item_id=?", (item_id,))
    for e in entries:
        conn.execute("INSERT INTO item_owners(item_id, position, owner_raw, kind, person_id, candidates) "
                     "VALUES (?,?,?,?,?,?)",
                     (item_id, e.position, e.owner_raw, e.kind, e.person_id,
                      json.dumps(e.candidates) if e.kind == "ambiguous" else None))


def owner_entries_by_item(conn: sqlite3.Connection) -> dict[int, list[tuple]]:
    out: dict[int, list[tuple]] = {}
    for r in conn.execute("SELECT * FROM item_owners ORDER BY item_id, position"):
        cands = json.loads(r["candidates"]) if r["candidates"] else []
        out.setdefault(r["item_id"], []).append((r["kind"], r["person_id"], r["owner_raw"], cands))
    return out


def set_links(conn: sqlite3.Connection, links: dict[int, tuple[int | None, int | None]]) -> None:
    """Only touches group_id / superseded_by (FR-DB-8)."""
    conn.executemany("UPDATE action_items SET group_id=?, superseded_by=? WHERE id=?",
                     [(g, s, i) for i, (g, s) in links.items()])


# --- reads -------------------------------------------------------------------
def fetch_items(conn: sqlite3.Connection) -> list[Item]:
    people = {p.id: p for p in all_people(conn)}
    owners: dict[int, list[OwnerView]] = {}
    for kind_rows in conn.execute("SELECT * FROM item_owners ORDER BY item_id, position"):
        cand_ids = json.loads(kind_rows["candidates"]) if kind_rows["candidates"] else []
        p = people.get(kind_rows["person_id"]) if kind_rows["person_id"] else None
        owners.setdefault(kind_rows["item_id"], []).append(OwnerView(
            kind=kind_rows["kind"], owner_raw=kind_rows["owner_raw"], person_id=kind_rows["person_id"],
            person_name=p.full_name if p else None, first_name=p.first_name if p else None,
            candidate_ids=cand_ids, candidate_names=[people[c].full_name for c in cand_ids if c in people]))
    items = []
    for r in conn.execute(
            "SELECT i.*, m.file_name, m.title, m.meeting_date FROM action_items i "
            "JOIN meetings m ON m.id=i.meeting_id ORDER BY i.id"):
        items.append(Item(
            id=r["id"], meeting_id=r["meeting_id"], file_name=r["file_name"], meeting_title=r["title"],
            meeting_date=_d(r["meeting_date"]), line_no=r["line_no"], source_kind=r["source_kind"],
            raw_text=r["raw_text"], task=r["task"], due_raw=r["due_raw"], due_date=_d(r["due_date"]),
            status=r["status"], group_id=r["group_id"], superseded_by=r["superseded_by"],
            owners=owners.get(r["id"], [])))
    return items


def count_items(conn: sqlite3.Connection, source_files: list[str]) -> int:
    if not source_files:
        return 0
    marks = ",".join("?" * len(source_files))
    return conn.execute(
        f"SELECT COUNT(*) FROM action_items i JOIN meetings m ON m.id=i.meeting_id "
        f"WHERE m.source_file IN ({marks})", source_files).fetchone()[0]


def get_item(conn: sqlite3.Connection, item_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT id, status, superseded_by, task FROM action_items WHERE id=?",
                        (item_id,)).fetchone()


def mark_done(conn: sqlite3.Connection, item_id: int, today: date) -> None:
    with conn:
        conn.execute("UPDATE action_items SET status='done', done_source='cli', completed_at=? WHERE id=?",
                     (today.isoformat(), item_id))
