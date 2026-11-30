# ActionTrack

A small command-line tool that reads a folder of Markdown meeting notes, extracts the action items
(owner, task, due date, source file, status), lets you list and close them, and drafts Gmail
follow-ups. **It never sends email: it only creates drafts.**

Python 3.11+, standard library only, one local SQLite file.

## Install

```
git clone <this repo> && cd actiontrack-cli
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -e .[test]            # installs the `actiontrack` command and pytest
```
Without installing: `set PYTHONPATH=src` (macOS/Linux: `export PYTHONPATH=src`) and use
`python -m actiontrack ...` instead of `actiontrack ...`.

## Configuration

| Setting | How | Default |
|---|---|---|
| Database file | `--db PATH` or env `ACTIONTRACK_DB` | `./actiontrack.db` |
| "Today" (for overdue / relative dates in output; useful for testing) | `--today YYYY-MM-DD` | system date |
| Gmail connector tool name | env `ACTIONTRACK_GMAIL_TOOL` | `mcp__claude_ai_Gmail__create_draft` |
| Show Python tracebacks | env `ACTIONTRACK_DEBUG=1` (any non-empty value) | off |

See `.env.example` for a template of the environment variables. ActionTrack reads real environment
variables only; it does not load a `.env` file itself, so export them in your shell first.

`--db` and `--today` go before or after the command name. Exit codes: `0` success (including warnings and
"nothing found"), `1` runtime failure, `2` usage error.

## Usage

```
actiontrack ingest notes                          # parse every .md file in the folder
actiontrack list                                  # all current items
actiontrack list --owner "Priya Nair"             # full name, or a first name
actiontrack list --status overdue                 # open | done | overdue
actiontrack list --due-before 2026-10-15          # due strictly before the date
actiontrack list --show-duplicates                # also earlier mentions of repeated tasks
actiontrack done 42                               # mark item #42 done
actiontrack followup "Karan Joshi" --to karan@example.com   # one Gmail draft
actiontrack followup --all                        # one draft per person with open items
actiontrack followup "Karan Joshi" --dry-run      # print the draft instead of creating it
```

### What a note looks like
Plain header or YAML front matter, then action items as checkboxes (also `ACTION:` lines and
`| Owner | Action | Due |` tables):
```
# Meeting: Quote portal weekly
Date: 2026-09-15
Attendees: Priya Nair, Rahul Mehta, Anita Desai

- [ ] Anita to share updated wireframes by Thursday
- [x] Priya to send the revised quote to Acme
```
Details of every rule are in `specs/03-parsing.md` and `specs/04-owner-and-due-resolution.md`. Highlights:

- **Owners** are resolved against the meeting's attendees. A first name that matches two attendees
  (two Priyas, two Rahuls) is stored as **ambiguous**: the task is kept and shown as
  `Priya (ambiguous: Nair/Shah)`, assigned to nobody, and left out of follow-ups. Several owners
  (`Anita & Rahul to ...`) are all stored, and each sees the item in their follow-up.
- **Due dates** come from `by <date>` / `due <date>`, or a date expression at the very end of the task (`... summary tomorrow`) unless it follows `from/on/for/until/to` (so `freeze edits from 9 Oct` has no due date); `by Friday` means the first Friday after the
  meeting day. Dates that can't be resolved confidently stay empty (the raw text is shown as `[mid-October]`).
- **Undated or headerless notes are kept**; relative dates in them are left empty and a warning is printed.
- **Repeated tasks** raised again in later meetings are linked when they are very similar and have the same
  owner; only the latest mention is listed (`+N earlier mentions hidden`). Nothing is ever deleted, and
  `--show-duplicates` shows every mention with its source file. `done` on an old mention closes the current one.
- **Status**: `overdue` = not done and due before today; `open` = not done and not overdue.
- Malformed files (empty, binary) are skipped with a message; the rest are still ingested.
- Re-running `ingest` is safe: unchanged files are skipped, item IDs are stable, and items you marked done
  with `done` stay done. The notes themselves are never modified.

### Gmail drafts
`followup` runs the Claude Code CLI headlessly:

```
claude -p --allowedTools mcp__claude_ai_Gmail__create_draft --disallowedTools <send/reply/forward tools> --tools "" --output-format json
```
so only the Gmail **create-draft** tool can run (all built-in tools are disabled and the send tools are
explicitly denied). Requirements: Claude Code installed and on `PATH`, signed in, with the Gmail connector
connected. The draft text (task names, people, dates) is passed to Claude. If the draft can't be created,
the text is printed so nothing is lost and the exit code is 1. Use `--dry-run` to preview. Running `followup`
twice creates two drafts. The notes contain names only, so pass `--to EMAIL` for a recipient (single person)
or add one in Gmail.

## Development

```
pytest                       # 193 tests, ~8 s
pytest -k ac_dup             # by spec ID (tests are named after the AC-* they cover)
```
The project follows spec-driven development: `specs/` is the source of truth, `CLAUDE.md` describes the
workflow, and `.claude/skills/` holds project skills (spec-writer, architecture-review, markdown-parser,
testing, actiontrack-review). `notes/` is the read-only acceptance fixture.

```
src/actiontrack/
  cli.py          argparse, printing, exit codes (no business logic)
  ingest.py       orchestration: parse -> store -> derive owners -> link duplicates
  parsing.py  dates.py  owners.py  duplicates.py  queries.py  followup.py     pure logic
  db.py  repository.py                                                       SQLite schema and all SQL
  gmail.py        the only module that spawns `claude`
  models.py  errors.py
tests/            unit, integration and acceptance tests (the real notes/ folder is the fixture)
specs/            requirements, data model, architecture, decisions
```

## How it was built

The project was built with **spec-driven development** using Claude Code; the full conversation is in
[`claude-code-session.md`](claude-code-session.md).

1. **Understand the data first.** All 36 sample notes were read before any code, and the findings
   (date/attendee/owner/due-date formats, duplicates, the two Priyas and two Rahuls, malformed files,
   look-alike checkboxes that are not tasks) were written to [`notes-analysis.md`](notes-analysis.md).
2. **Specifications.** The requirements were turned into testable specs in [`specs/`](specs/README.md):
   commands, data model, parsing, owner/due resolution, duplicates, error handling and Gmail drafts. Every
   feature has behaviour, edge cases and acceptance criteria (`FR-*`/`AC-*`) that cite real sample files.
   Open questions were collected in `specs/DECISIONS.md` and settled before coding.
3. **Architecture and project setup.** `specs/08-architecture.md` defines the modules and boundaries.
   `CLAUDE.md` and five project skills (`spec-writer`, `architecture-review`, `markdown-parser`, `testing`,
   `actiontrack-review`) keep later work tied to the specs.
4. **Implementation and tests.** Code was written module by module and checked against the acceptance
   criteria; the tests are named after the spec IDs they cover. Where the implementation found a conflict
   in the specs (a bare `tomorrow` with no `by`), it was raised and decided rather than guessed
   (decision I1 in `specs/DECISIONS.md`, rule FR-DUE-1b).
5. **Review.** A final spec-conformance review used the `actiontrack-review` skill.

### Design in brief
- **Pure core, thin edges.** Parsing, date/owner resolution, duplicate detection and draft rendering are
  pure functions with no I/O or clock. Only `db`/`repository`, `ingest`, `gmail` and `cli` touch the outside
  world, and a test enforces that pure modules import none of them.
- **Store facts, derive interpretations.** The raw line, owner names as written and due phrase are stored.
  Owner entries and duplicate links are recomputed from them after every ingest, so file order never matters
  and re-running ingest is idempotent.
- **Ingest flow.** For each file: classify and parse into a `ParsedNote` (or skip with a reason), then store
  in one transaction. After all files: resolve owners against the full attendee roster, then link duplicates.
  One bad file never stops the run.
- **Parsing.** A hand-written, line-oriented parser (no Markdown or YAML library) that first masks fenced
  code, HTML comments and blockquotes while keeping line numbers, then extracts checkboxes, `ACTION:` lines
  and tables.
- **Never guess.** Ambiguity and unresolved dates are stored as explicit states (`ambiguous`, `unknown`,
  empty due date with the raw text kept) rather than resolved by heuristics.
- **Never delete.** Duplicate linking only sets `group_id`/`superseded_by`; every mention keeps its source
  file and line. An item disappears only when its line is removed from a note and the note is re-ingested.
- **Drafts only.** The sole Gmail operation is create-draft, enforced by an allow-list plus a deny-list in
  `gmail.py`, the only module that spawns a process. Tests inject a fake runner, so the real `claude` and
  Gmail are never touched by the suite.
- **Stack.** Python 3.11+, standard library only (`argparse`, `sqlite3`, `re`, `subprocess`), `pytest` for tests.

## Known limitations
- Live Gmail drafting depends on your local Claude Code setup and was verified only with a fake runner,
  not against a real mailbox.
- Ambiguous owners can't be resolved from the CLI yet (a future `actiontrack assign <task-id> <owner>`).
- Only the date phrases in `specs/04` §B2 are understood; others stay unresolved.
- Duplicate matching is deliberately conservative (word overlap ≥ 0.70 and same owners): reworded
  restatements below that threshold stay as separate items.
- Folders are scanned non-recursively; only `.md` files are read; removed note files are not pruned from the DB.
