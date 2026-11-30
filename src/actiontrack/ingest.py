"""Ingest orchestration (specs/01 section 1, specs/08 section 3).

Per file: parse -> store (one transaction each). After all files: re-derive owners for every item
against the current roster, then relink duplicates. Both derived steps are global so results never
depend on file order (FR-DB-4/5).
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

from . import repository as repo
from .duplicates import DupItem, link
from .models import IngestReport, ParsedNote, Skip
from .owners import resolve_owners
from .parsing import parse_note


def ingest_folder(conn: sqlite3.Connection, folder: Path) -> IngestReport:
    report = IngestReport()
    files = sorted((p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".md"),
                   key=lambda p: p.name)
    processed: set[str] = set()  # source_file of notes (re)ingested in this run
    known: list[str] = []

    for path in files:
        source = str(path.resolve())
        try:
            raw = path.read_bytes()
        except OSError as exc:
            report.skipped.append((path.name, f"cannot read file: {exc.strerror or exc}"))
            continue
        digest = hashlib.sha256(raw).hexdigest()
        if repo.get_meeting_hash(conn, source) == digest:
            report.unchanged.append(path.name)
            known.append(source)
            continue
        try:
            parsed = parse_note(path.name, raw)
            if isinstance(parsed, Skip):
                report.skipped.append((path.name, parsed.reason))
                continue
            with conn:  # one transaction per file (FR-ING-2)
                repo.store_note(conn, source, path.name, digest, parsed)
        except Exception as exc:  # a bad file must never abort the run (principle 1, specs/06)
            report.skipped.append((path.name, f"internal error: {type(exc).__name__}: {exc}"))
            continue
        report.ingested.append(path.name)
        processed.add(source)
        known.append(source)
        for line, msg in parsed.warnings:
            report.warnings.append((path.name, line, msg))
        if parsed.meeting_date is None:
            report.undated.append((path.name, len(parsed.items),
                                   sum(1 for i in parsed.items if i.due_date is not None)))

    with conn:
        _derive_owners(conn, processed, report)
        _derive_links(conn)
    report.total_items = repo.count_items(conn, known)
    return report


def _derive_owners(conn: sqlite3.Connection, processed: set[str], report: IngestReport) -> None:
    """FR-DB-4: re-derive every item's owner entries from owner_names + attendees + roster."""
    roster = repo.all_people(conn)
    by_id = {p.id: p for p in roster}
    attendee_ids = repo.attendees_by_meeting(conn)
    sources = {r["id"]: r["source_file"] for r in conn.execute("SELECT id, source_file FROM meetings")}
    for row in repo.items_for_resolution(conn):
        attendees = [by_id[i] for i in attendee_ids.get(row["meeting_id"], [])]
        entries, warns = resolve_owners(json.loads(row["owner_names"]), attendees, roster)
        repo.replace_item_owners(conn, row["id"], entries)
        if sources[row["meeting_id"]] in processed:
            for w in warns:
                report.warnings.append((row["file_name"], row["line_no"], w))


def _derive_links(conn: sqlite3.Connection) -> None:
    """FR-DB-5: recompute duplicate groups over all items."""
    entries = repo.owner_entries_by_item(conn)
    dup_items = [DupItem(r["id"], r["meeting_date"], r["file_name"], r["line_no"] or 0, r["task"],
                         entries.get(r["id"], []))
                 for r in repo.items_for_resolution(conn)]
    repo.set_links(conn, link(dup_items))
