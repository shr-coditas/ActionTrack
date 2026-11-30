# 01 – CLI Commands

Invocation: `actiontrack [--db PATH] [--today YYYY-MM-DD] <command> …`
- DB path: `--db`, else env `ACTIONTRACK_DB`, else `./actiontrack.db`. Created on first `ingest`; other commands on a missing DB fail with a hint to run `ingest` (FR-GLOBAL-2).
- `--today`: testing aid; affects "overdue" and relative-date display only, never stored data.

**FR-GLOBAL-1** Exit codes: `0` success (including "nothing found" and warnings), `1` runtime failure, `2` usage/argument error. See `06`.
**FR-GLOBAL-2** Read-only commands (`list`) never create or modify the DB file.

---

## 1. `actiontrack ingest <folder>`

### Behavior
- **FR-ING-1** Reads every `*.md` file directly in `<folder>` (non-recursive; extension match case-insensitive). Other extensions ignored silently.
- **FR-ING-2** For each file: parse (`03`), resolve owners and due dates (`04`), store (`02`). Each file is processed in its own transaction; a failure in one file never aborts or rolls back others.
- **FR-ING-3** After all files: recompute duplicate links across the whole DB (`05`).
- **FR-ING-4** Idempotent: ingesting the same folder twice yields an identical DB (same item IDs). Unchanged files (same SHA-256) are skipped fast. Changed files are re-synced per `02` §Re-ingest.
- **FR-ING-5** Prints a summary to stdout, warnings/skips to stderr:
  ```
  Ingested 33 files, skipped 2. 119 action items.
  warn  2026-09-23-standup.md: no Attendees line; owners resolved against global roster
  skip  scratch.md: not valid UTF-8 text
  ```
- **FR-ING-6** Exit `0` even when files were skipped. Exit `1` only if the folder is missing/unreadable or the DB can't be opened/written.

### Edge cases
| Case | Behavior |
|---|---|
| Folder doesn't exist / is a file | stderr `error: folder not found: X`, exit 1 |
| Folder has no `.md` files | `Ingested 0 files, skipped 0.`, exit 0 |
| File removed since last ingest | its rows stay (no pruning in MVP) |
| Same filename in two ingested folders | keyed by absolute path, so both kept |
| Read-only DB / disk full | exit 1, no partial file state (transaction rollback) |

### Acceptance criteria
- **AC-ING-1** Given the `notes/` fixture, when `ingest notes` runs, then summary reports 33 files ingested, 2 skipped (`2026-09-09-notes-final-v2.md`, `scratch.md`), 119 items (incl. `untitled.md`'s 2 and the offsite `ACTION:`/table items), exit 0.
- **AC-ING-2** Given the fixture already ingested, when `ingest notes` is run again, then item count and every item ID are unchanged and output says 33 files unchanged.
- **AC-ING-3** Given a note edited to add one checkbox line, when re-ingested, then only that file is re-synced and exactly one new item appears; other IDs unchanged.
- **AC-ING-4** `ingest nonexistent` → exit 1 with message; DB not created.
- **AC-ING-5** `2026-09-19-offsite-draft.txt` produces no output and no rows.

---

## 2. `actiontrack list`

Options (all combinable, AND semantics):
| Option | Meaning |
|---|---|
| `--owner NAME` | Case-insensitive. Full name (`Priya Nair`) matches items that have that person as **any** of their owners. A bare first name (`Priya`) matches every resolved person with that first name **plus** items with an ambiguous owner entry for that first name. |
| `--status open\|done\|overdue` | `done`: status done. `overdue`: not done **and** due date < today. `open`: not done and **not** overdue (mutually exclusive categories) **[DECISION D4]**. |
| `--due-before DATE` | ISO date. Items with due date **strictly before** DATE. Items with no/unresolved due date are excluded. |
| `--show-duplicates` | Also show superseded earlier mentions, each with its own source file (default hides them, `05`). |

### Behavior
- **FR-LST-1** Output: fixed-width text table, columns `ID  STATUS  OWNER  DUE  TASK  SOURCE`. `STATUS` ∈ `open | overdue | done` (overdue is computed, never stored). `SOURCE` = note filename.
- **FR-LST-2** Owner display: comma-separated owners, each as full name; `Priya (ambiguous: Nair/Shah)`; `(everyone)`; `(unassigned)`; or `Dave (unknown)`. Example: `Anita Desai, Rahul Mehta`.
- **FR-LST-3** Due display: ISO date; `-` when none; raw text in brackets when unresolved, e.g. `[mid-October]`.
- **FR-LST-4** Sort: due date ascending (no/unresolved due last), then ID.
- **FR-LST-5** No `--status` filter ⇒ all statuses.
- **FR-LST-6** Zero matches ⇒ `No items found.` exit 0.
- **FR-LST-7** Footer line: `N items` (and `(+M earlier mentions hidden)` when applicable).

### Edge cases
- Invalid `--status` value or unparseable `--due-before` ⇒ exit 2 with usage message.
- `--owner` with no match ⇒ `No items found.` (not an error).
- `--owner Priya` when only ambiguous items exist for Priya ⇒ they are listed (shown as ambiguous).
- Unresolved-due items never satisfy `--due-before` and never count as overdue.

### Acceptance criteria
- **AC-LST-1** Fixture, `--today 2026-10-01 list --status overdue`: contains the open Anita wireframes item (due 2026-09-24 from `2026-09-22`); does not contain `[x]` items; every row's due date < 2026-10-01.
- **AC-LST-2** `list --owner "Priya Nair"` returns only items from Nair-resolved lines (e.g. revised-quote-to-Acme) and none resolved to Priya Shah.
- **AC-LST-3** `list --owner Priya` also lists the ambiguous `2026-09-17` "sign off the cutover checklist" item, labelled `ambiguous: Nair/Shah`.
- **AC-LST-4** `list --due-before 2026-09-10` excludes items with no due date and the item due exactly 2026-09-10.
- **AC-LST-5** `list --status pending` (invalid value) is rejected with usage text, exit 2; `--due-before 10/05/2026` likewise.
- **AC-LST-6** `list` shows only the latest mention per linked task; `--show-duplicates` shows all rows.
- **AC-LST-7** `list --owner "Rahul Mehta"` and `list --owner Anita` both include the shared `2026-09-18` "agree on the component API" item, displayed as `Anita Desai, Rahul Mehta`.

---

## 3. `actiontrack done <id>`

### Behavior
- **FR-DON-1** `<id>` is the integer shown by `list`. Marks the item done: `status=done`, `done_source=cli`, `completed_at=today`.
- **FR-DON-2** If `<id>` is a superseded duplicate, the **current** (latest) item of its group is marked done, and the message says so: `Marked #57 done (#12 was an earlier mention of the same task).`
- **FR-DON-3** Already done ⇒ `#57 is already done.` exit 0 (idempotent).
- **FR-DON-4** Never edits the Markdown note files.
- **FR-DON-5** A CLI-done mark survives re-ingest (`02`).
- **FR-DON-6** Prints the item: `Marked #57 done: Priya Nair – send the revised quote to Acme`.

### Edge cases
- Unknown id ⇒ `error: no item with id 999`, exit 1.
- Non-integer id ⇒ usage error, exit 2.
- Ambiguous/unassigned/group-owned items can be marked done like any other.

### Acceptance criteria
- **AC-DON-1** Mark an open item done; `list --status done` now includes it; `list --status open|overdue` doesn't.
- **AC-DON-2** Run `done` twice on the same id ⇒ both exit 0, second says already done.
- **AC-DON-3** `done` an item, re-ingest the unchanged folder ⇒ item still done.
- **AC-DON-4** `done 99999` ⇒ exit 1; DB unchanged.

---

## 4. `actiontrack followup (<owner> | --all) [--to EMAIL] [--dry-run]` **[D1–D3]**

Creates Gmail **draft(s)** listing open and overdue items. Never sends. Mechanism and content in `07`.

### Behavior
- **FR-FOL-1** Exactly one of `<owner>` or `--all` is required (else exit 2).
- **FR-FOL-2** `<owner>` follows `list --owner` matching but must identify exactly **one** person. A first name matching several people ⇒ exit 2 listing them (`Priya matches: Priya Nair, Priya Shah – use the full name`).
- **FR-FOL-3** `--all` ⇒ one draft per person (resolved owners only) with ≥ 1 included item.
- **FR-FOL-4** Included for person P: items with P among their owners (D10: shared items appear for every owner), status open or overdue, not superseded. Overdue first (most overdue first), then open by due date, undated last.
- **FR-FOL-5** Never included: done items, superseded mentions, items whose only matching owner entry is ambiguous/group/unassigned/unknown. When ambiguous items could belong to P, print to stderr: `3 ambiguous items may also belong to Priya Nair and were not included.`
- **FR-FOL-6** No included items ⇒ `Nothing to follow up for X.` exit 0, no draft, no `claude` call.
- **FR-FOL-7** `--dry-run` prints To/Subject/body to stdout; creates nothing.
- **FR-FOL-8** `--to EMAIL` is allowed only with `<owner>`; with `--all` ⇒ exit 2.
- **FR-FOL-9** Success output: `Draft created for Priya Nair (4 items: 1 overdue, 3 open). Draft id: <id>`. For `--all`, one such line per person plus a total.
- **FR-FOL-10** Only the create-draft operation is permitted (FR-GML-1).

### Edge cases
- Unknown owner ⇒ `error: no person named X`, exit 1.
- `claude` missing / Gmail not authorised / timeout ⇒ exit 1; draft text printed to stdout (`--all`: continue with others, exit 1 at the end).
- Same command twice ⇒ two drafts.

### Acceptance criteria
- **AC-FOL-1** `--today 2026-10-20 followup "Priya Nair" --dry-run`: an Overdue and an Open section; every item has Priya Nair among its owners; no done or superseded items; no ambiguous items.
- **AC-FOL-2** `followup Priya` ⇒ exit 2 naming both Priyas.
- **AC-FOL-3** Owner with no open items ⇒ "Nothing to follow up", exit 0, runner not called.
- **AC-FOL-4** Runner stubbed to fail ⇒ exit 1, body on stdout.
- **AC-FOL-5** `followup` and `followup X --all` both exit 2.
- **AC-FOL-6** `followup --all --dry-run` prints one block per person with items; the shared `2026-09-18` item appears under both Anita Desai and Rahul Mehta.
- **AC-FOL-7** `followup "Priya Nair" --to p@example.com` passes that address to the runner.
