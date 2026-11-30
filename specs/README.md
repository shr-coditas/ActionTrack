# ActionTrack – MVP Specifications

Status: **DRAFT for review.** Nothing is implemented. Items marked **[DECISION D#]** are open and listed in `DECISIONS.md`; each has a recommended default that the spec assumes until you say otherwise.

## Purpose
`actiontrack` turns a folder of Markdown meeting notes into a queryable list of action items (owner, task, due date, source file, status), lets you mark items done, and drafts (never sends) a Gmail follow-up per owner.

## Spec map
| File | Covers |
|---|---|
| `01-cli-commands.md` | `ingest`, `list`, `done`, `followup` – behavior, edge cases, acceptance criteria |
| `02-data-model.md` | SQLite schema, keys, re-ingest/idempotency rules |
| `03-parsing.md` | How a note file is read: header, attendees, which lines are action items, what is ignored |
| `04-owner-and-due-resolution.md` | Owner → person; due phrase → real date |
| `05-duplicate-detection.md` | Linking repeated tasks across meetings, status carry-over |
| `06-error-handling.md` | Skipped files, warnings, exit codes, message format |
| `07-gmail-draft.md` | Draft content, "never sends" guarantee, connector boundary |
| `08-architecture.md` | Modules, data flow, project layout, testing approach (proposed) |
| `DECISIONS.md` | Decision log |

## MVP scope (in)
- 4 commands: `ingest`, `list`, `done`, `followup` (`followup <owner>` and `followup --all`).
- Parse `.md` files in one folder. Action items in three identifiable formats: checkbox lines (`-`/`*`/`+`, `[ ]`/`[x]`/`[X]`, nested), `ACTION:` lines, and `Owner | Action | Due` tables.
- One local SQLite file.
- Owner resolution against attendee lists with explicit `ambiguous` state; **several owners per item**.
- Due-date resolution for the phrases found in the sample notes; **uncertain dates are left empty, never guessed**.
- Undated/headerless notes are **kept** and mined for whatever is confidently identifiable.
- High-confidence duplicate linking; nothing is ever deleted.
- Gmail **draft** creation only, via `claude -p` restricted to the create-draft tool.

## Out of scope (explicitly not MVP)
Editing/writing back to notes · `assign` / manual owner or duplicate resolution (planned later: `actiontrack assign <task-id> <owner>`) · recursive folder scan · other file types (`.txt`, `.docx`) · JSON/CSV export · reminders/scheduling · sending email · email address lookup beyond `--to` · multi-user/sync · config files beyond env vars · date expressions beyond `04` §B2 · inferring tasks from prose · `TODO:` lines and table Status columns.

## Conventions
- Requirement IDs `FR-<area>-<n>`; acceptance criteria `AC-<area>-<n>`.
- "Fixture" = the 36 files in `notes/`. Acceptance criteria cite them so they double as the test plan.
- "today" = local date, overridable with global `--today YYYY-MM-DD` (needed for deterministic tests; the fixture is dated Sep–Oct 2026).
- Dates stored/printed as ISO `YYYY-MM-DD`.
- `D#` references point to `DECISIONS.md`.

## Fixture facts the acceptance criteria rely on
- 35 `.md` files → **33 ingested**, **2 skipped** (`2026-09-09-notes-final-v2.md` empty, `scratch.md` binary).
- `2026-09-19-offsite-draft.txt` is never read (wrong extension).
- `untitled.md` (no header/date/attendees) is **kept**: 2 items, undated.
- **119 action items** in total: 118 checkbox-looking lines in `.md` files − 1 inside a fenced code block (`2026-10-09-security-review.md`) = 117 checkbox items, + 1 `ACTION:` line + 1 table row (both in `2026-09-30-q4-offsite.md`). The blockquoted checkbox (`2026-09-21`) and HTML-commented one (`2026-10-09`) are ignored.
- 9 people on the roster (7 distinct first names; two Priyas, two Rahuls).
- 7 ambiguous-owner items (6 in dated notes + 1 in `untitled.md`).
