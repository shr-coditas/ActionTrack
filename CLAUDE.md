# ActionTrack

CLI (`actiontrack`) that ingests Markdown meeting notes, extracts action items (owner, task, due date, source, status), and lists them, marks them done, and drafts Gmail follow-ups (never sends). Python 3.11+, stdlib only, SQLite.

## Source of truth: specs first (SDD)
**Before implementing or changing anything, read the relevant spec in `specs/`.** Behaviour is defined there, not in your head or in the code.

| Working on | Read |
|---|---|
| Any command's behaviour/flags/exit codes | `specs/01-cli-commands.md` |
| Tables, IDs, re-ingest | `specs/02-data-model.md` |
| Reading notes | `specs/03-parsing.md` |
| Owners, due dates | `specs/04-owner-and-due-resolution.md` |
| Duplicates | `specs/05-duplicate-detection.md` |
| Errors/warnings/messages | `specs/06-error-handling.md` |
| Gmail | `specs/07-gmail-draft.md` |
| Module layout and boundaries | `specs/08-architecture.md` |
| Why the data looks like it does | `notes-analysis.md` |
| Resolved/open decisions | `specs/DECISIONS.md` |

Workflow for every change:
1. Find the governing `FR-*`/`AC-*` IDs. If none cover it, **stop and propose a spec change** (use the `spec-writer` skill); don't invent behaviour.
2. Write/adjust tests from the acceptance criteria first (`testing` skill), then implement.
3. Reference spec IDs in test names and commit messages.
4. Never change a spec silently to match code. Spec changes need the user's approval, and DECISIONS.md must be updated.
5. Out-of-scope items (see `specs/README.md`) are not to be built "while we're here".

## Non-negotiables
- **Never send email.** The only Gmail operation is create-draft via `claude -p` (`gmail.py`). Send tool names may appear only in the deny-list constant there.
- **Never delete action items** except when their source line disappears on re-ingest (FR-DB-8). Duplicate linking only sets `group_id`/`superseded_by`.
- **Never guess.** Ambiguous owner ⇒ `ambiguous`; unresolvable date ⇒ `NULL` with `due_raw`. No heuristics beyond the specs.
- **`notes/` is a read-only fixture.** Never edit, rename or add files there; put synthetic cases in `tests/fixtures/`. The tool itself never writes to note files.
- A bad note never aborts ingest: skip/warn per `specs/06`.

## Architecture in brief (full detail: `specs/08-architecture.md`)
- Pure core: `dates`, `parsing`, `owners`, `duplicates`, `queries`, `followup` — no I/O, no clock, no DB, no subprocess. Pass `today` and dates in.
- Edges: `db`/`repository` (all SQL), `ingest` (orchestration), `gmail` (subprocess), `cli` (argparse + printing, no business logic).
- Store facts (raw text, owner words, due phrase); **derive** owner entries and duplicate links after every ingest so order never matters.
- Dependencies point inward; pure modules never import `sqlite3`, `subprocess`, or call `date.today()`.

## Layout
`src/actiontrack/` code · `tests/` pytest · `specs/` requirements · `notes/` sample data · `.claude/skills/` project skills.

## Commands
```
pip install -e .[test]       # install + pytest
pytest                       # all tests
pytest -k ac_dup             # by spec ID
actiontrack --db /tmp/t.db --today 2026-10-20 ingest notes
```
Use `--today` (never the real clock) and a temp `--db` in tests and manual checks; sample notes are dated Sep–Oct 2026.

## Conventions
- Type-hinted, `dataclass`es for data, small functions, early returns. No classes where a function will do.
- Standard library only; adding a dependency requires user approval.
- SQL only in `repository.py`, always parameterised.
- Dates are `datetime.date` internally and ISO strings in SQLite/output.
- User-facing messages exactly as in `specs/06`; warnings/errors to stderr, results to stdout; exit codes 0/1/2.
- Regexes: compile at module level, comment non-obvious ones, cite the FR ID.
- No new files/modules beyond `specs/08` without asking. No comments restating code; comment *why*, with the spec ID.
- Windows is the primary dev OS: use `pathlib`, UTF-8 explicitly on file I/O, no shell-specific code.

## Test rules (details in the `testing` skill)
Acceptance numbers come from `specs/README.md` §Fixture facts (33 ingested, 2 skipped, 119 items). If a number changes, the spec changes first. Never call real Gmail or spawn `claude` in tests — inject a fake runner.

## Skills
`spec-writer` · `architecture-review` · `markdown-parser` · `testing` · `actiontrack-review` (in `.claude/skills/`). Use them rather than re-deriving their checklists.
