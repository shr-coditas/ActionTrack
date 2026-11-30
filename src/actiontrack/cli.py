"""Command-line interface (specs/01). Argument parsing, dispatch, printing and exit codes only."""
from __future__ import annotations

import argparse
import os
import re
import shutil
import sqlite3
import sys
from datetime import date
from pathlib import Path

from . import __version__, db, followup as fu, gmail, ingest as ingest_mod, queries
from . import repository as repo
from .errors import ActionTrackError, RuntimeFailure, UsageError
from .models import DraftContent, IngestReport, Item

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+$")


# --- helpers -----------------------------------------------------------------
def _err(msg: str) -> None:
    print(msg, file=sys.stderr)


def _iso_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f'invalid date "{value}"; use YYYY-MM-DD') from None


def owners_text(item: Item) -> str:
    """FR-LST-2."""
    parts = []
    for o in item.owners:
        if o.kind == "person":
            parts.append(o.person_name)
        elif o.kind == "ambiguous":
            lasts = "/".join((n.split(" ", 1)[1] if " " in n else n) for n in o.candidate_names)
            parts.append(f"{o.owner_raw} (ambiguous: {lasts})")
        elif o.kind == "group":
            parts.append("(everyone)")
        elif o.kind == "unknown":
            parts.append(f"{o.owner_raw} (unknown)")
        else:
            parts.append("(unassigned)")
    return ", ".join(parts) if parts else "(unassigned)"


def due_text(item: Item) -> str:
    """FR-LST-3."""
    if item.due_date is not None:
        return item.due_date.isoformat()
    return f"[{item.due_raw}]" if item.due_raw else "-"


def _plural(n: int, one: str, many: str) -> str:
    return one if n == 1 else many


# --- parser ------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    def common(default):
        p = argparse.ArgumentParser(add_help=False)
        p.add_argument("--db", metavar="PATH", default=default,
                       help="SQLite file (default: $ACTIONTRACK_DB or ./actiontrack.db)")
        p.add_argument("--today", metavar="YYYY-MM-DD", type=_iso_date, default=default,
                       help="treat this date as today (for testing)")
        return p

    parser = argparse.ArgumentParser(
        prog="actiontrack", parents=[common(None)],
        description="Track action items from Markdown meeting notes.")
    parser.add_argument("--version", action="version", version=f"actiontrack {__version__}")
    sub = parser.add_subparsers(dest="command", required=True, metavar="<command>")
    shared = common(argparse.SUPPRESS)

    p = sub.add_parser("ingest", parents=[shared], help="parse every .md note in a folder")
    p.add_argument("folder")

    p = sub.add_parser("list", parents=[shared], help="show action items")
    p.add_argument("--owner", metavar="NAME", help="full name, or first name")
    p.add_argument("--status", choices=["open", "done", "overdue"])
    p.add_argument("--due-before", metavar="DATE", type=_iso_date, help="due date strictly before DATE")
    p.add_argument("--show-duplicates", action="store_true", help="also show earlier mentions")

    p = sub.add_parser("done", parents=[shared], help="mark an item done")
    p.add_argument("id", type=int)

    p = sub.add_parser("followup", parents=[shared], help="create Gmail draft(s) listing open items (never sends)")
    p.add_argument("owner", nargs="?", help="person to follow up with")
    p.add_argument("--all", action="store_true", help="one draft per person with open items")
    p.add_argument("--to", metavar="EMAIL", help="recipient (single owner only)")
    p.add_argument("--dry-run", action="store_true", help="print the draft instead of creating it")
    return parser


# --- commands ----------------------------------------------------------------
def cmd_ingest(args, dbpath: str) -> int:
    folder = Path(args.folder)
    if not folder.is_dir():
        raise RuntimeFailure(f"folder not found: {folder}")
    conn = db.connect(dbpath, create=True)
    try:
        report = ingest_mod.ingest_folder(conn, folder)
    finally:
        conn.close()
    _print_ingest(report)
    return 0


def _print_ingest(r: IngestReport) -> None:
    for file, reason in r.skipped:
        _err(f"skip: {file}: {reason}")
    for file, line, msg in sorted(r.warnings, key=lambda w: (w[0], w[1] or 0)):
        _err(f"warn: {file}:{line}: {msg}" if line else f"warn: {file}: {msg}")
    for file, n, valid in r.undated:
        unknown = n - valid
        _err(f"WARNING: {file} has no identifiable meeting date.")
        _err(f"Extracted {n} action {_plural(n, 'item', 'items')}.")
        _err(f"- {valid} {_plural(valid, 'item has', 'items have')} a valid due date.")
        if unknown == 1:
            _err("- 1 item has an unknown due date.")
        else:
            _err(f"- {unknown} items have unknown due dates.")
    n = len(r.ingested)
    unchanged = f", {len(r.unchanged)} files unchanged" if r.unchanged else ""
    print(f"Ingested {n} {_plural(n, 'file', 'files')}{unchanged}, skipped {len(r.skipped)}. "
          f"{r.total_items} action items.")


def _fit(s: str, width: int) -> str:
    return s if len(s) <= width else s[: max(width - 1, 1)] + "…"


def cmd_list(args, dbpath: str, today: date) -> int:
    conn = db.connect(dbpath, create=False)
    try:
        items = repo.fetch_items(conn)
    finally:
        conn.close()
    matched = queries.filter_items(items, today, args.owner, args.status, args.due_before)
    hidden = sum(1 for i in matched if i.superseded_by is not None)
    shown = matched if args.show_duplicates else [i for i in matched if i.superseded_by is None]
    shown = queries.sort_items(shown)
    if not shown:
        print("No items found.")
        return 0
    rows = [(f"{i.id}{'*' if i.superseded_by is not None else ''}", queries.status_of(i, today),
             _fit(owners_text(i), 40), due_text(i), i.task, i.file_name) for i in shown]
    headers = ("ID", "STATUS", "OWNER", "DUE", "TASK", "SOURCE")
    widths = [max(len(h), *(len(r[k]) for r in rows)) for k, h in enumerate(headers)]
    term = shutil.get_terminal_size((120, 24)).columns
    others = sum(w for k, w in enumerate(widths) if k != 4) + 2 * 5
    widths[4] = max(20, min(widths[4], term - others))
    for r in [headers, *rows]:
        cells = [(_fit(c, widths[k]) if k == 4 else c).ljust(widths[k]) for k, c in enumerate(r)]
        print("  ".join(cells).rstrip())
    footer = f"{len(shown)} {_plural(len(shown), 'item', 'items')}"
    if not args.show_duplicates and hidden:
        footer += f" (+{hidden} earlier {_plural(hidden, 'mention', 'mentions')} hidden)"
    print(footer)
    if args.show_duplicates and hidden:
        print("* = earlier mention of a task raised again in a later meeting")
    return 0


def cmd_done(args, dbpath: str, today: date) -> int:
    conn = db.connect(dbpath, create=False)
    try:
        row = repo.get_item(conn, args.id)
        if row is None:
            raise RuntimeFailure(f"no item with id {args.id}")
        target_id = row["superseded_by"] or row["id"]  # FR-DON-2
        target = repo.get_item(conn, target_id)
        if target["status"] == "done":
            print(f"#{target_id} is already done.")
            return 0
        repo.mark_done(conn, target_id, today)
        item = next(i for i in repo.fetch_items(conn) if i.id == target_id)
    finally:
        conn.close()
    if target_id != args.id:
        print(f"Marked #{target_id} done (#{args.id} was an earlier mention of the same task).")
    else:
        print(f"Marked #{target_id} done: {owners_text(item)} – {item.task}")
    return 0


def _resolve_person(conn: sqlite3.Connection, arg: str) -> tuple[int, str]:
    """FR-FOL-2: the argument must identify exactly one person."""
    a = " ".join(arg.lower().split())
    people = repo.all_people(conn)
    if " " in a:
        hits = [p for p in people if p.full_name.lower() == a]
    else:
        hits = [p for p in people if p.first_name.lower() == a]
    if not hits:
        raise RuntimeFailure(f'no person named "{arg}"')
    if len(hits) > 1:
        names = ", ".join(sorted(p.full_name for p in hits))
        raise UsageError(f'"{arg}" matches {names}; use the full name')
    return hits[0].id, hits[0].full_name


def _print_draft(to: str | None, d: DraftContent) -> None:
    print(f"To: {to or '(none)'}")
    print(f"Subject: {d.subject}")
    print()
    print(d.body)


def cmd_followup(args, dbpath: str, today: date, runner) -> int:
    if args.all == (args.owner is not None):
        raise UsageError("give exactly one of <owner> or --all")
    if args.all and args.to:
        raise UsageError("--to cannot be used with --all")
    if args.to and not _EMAIL.match(args.to):
        raise UsageError("invalid email address")

    conn = db.connect(dbpath, create=False)
    try:
        items = repo.fetch_items(conn)
        if args.all:
            targets = fu.people_with_items(items, today)
        else:
            targets = [_resolve_person(conn, args.owner)]
    finally:
        conn.close()

    created = 0
    failed: list[str] = []
    printed = 0
    for pid, name in targets:
        selected = fu.select_items(items, pid, today)
        if not selected:
            if not args.all:
                print(f"Nothing to follow up for {name}.")
            continue
        draft = fu.build_draft(name, pid, items, selected, today)
        if args.dry_run:
            if printed:
                print("-" * 60)
            _print_draft(args.to, draft)
            printed += 1
            continue
        try:
            draft_id = gmail.create_draft(args.to, draft.subject, draft.body, runner)
        except gmail.DraftError as exc:
            _err(f"error: could not create Gmail draft: {exc}")
            _print_draft(args.to, draft)  # FR-GML-8: never lose the text
            failed.append(name)
            continue
        created += 1
        print(f"Draft created for {name} ({draft.n_items} {_plural(draft.n_items, 'item', 'items')}: "
              f"{draft.n_overdue} overdue, {draft.n_open} open). Draft id: {draft_id}")

    if args.all:
        if not args.dry_run:
            msg = f"Created {created} {_plural(created, 'draft', 'drafts')}"
            if failed:
                msg += f", {len(failed)} failed ({', '.join(failed)})"
            print(msg + ".")
        n = fu.ambiguous_total(items)
        if n:
            _err(f"{n} {_plural(n, 'item has', 'items have')} an ambiguous owner and "
                 f"{_plural(n, 'was', 'were')} not included in any draft.")
    else:
        n = fu.ambiguous_for(items, targets[0][0])
        if n:
            _err(f"{n} ambiguous {_plural(n, 'item', 'items')} may also belong to {targets[0][1]} and "
                 f"{_plural(n, 'was', 'were')} not included.")
    return 1 if failed else 0


# --- entry point -------------------------------------------------------------
def main(argv: list[str] | None = None, runner: gmail.Runner | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as exc:  # argparse usage errors -> exit 2
        return exc.code if isinstance(exc.code, int) else 2
    dbpath = args.db or os.environ.get("ACTIONTRACK_DB") or "actiontrack.db"
    today = args.today or date.today()
    try:
        if args.command == "ingest":
            return cmd_ingest(args, dbpath)
        if args.command == "list":
            return cmd_list(args, dbpath, today)
        if args.command == "done":
            return cmd_done(args, dbpath, today)
        return cmd_followup(args, dbpath, today, runner)
    except ActionTrackError as exc:
        _err(f"error: {exc}")
        return exc.exit_code
    except sqlite3.Error as exc:
        _err(f"error: database error: {exc}")
        return 1
    except Exception as exc:  # FR AC-ERR-5
        if os.environ.get("ACTIONTRACK_DEBUG"):
            raise
        _err(f"error: unexpected failure: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
