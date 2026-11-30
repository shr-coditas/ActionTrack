---
name: markdown-parser
description: Implement or modify ActionTrack's note parsing - file classification, header/front matter, meeting dates, masking, checkbox/ACTION/table extraction, owner/task/due splitting, due-date resolution. Use for any work in parsing.py or dates.py or when a new note format or messy-input bug appears.
---

# markdown-parser

Rules live in `specs/03-parsing.md` and `specs/04-owner-and-due-resolution.md`; messy-data background is in `notes-analysis.md`. Read them; this skill only adds how to work safely.

## Shape
`parsing.parse_note(path_name, raw_bytes) -> ParsedNote | Skip`, pure. Order matters: decode/classify → header → meeting date → **mask** (comments, fences, blockquotes) → extract (checkbox, `ACTION:`, table) → split owner/task/due. Line-oriented regex; no Markdown or YAML library. Preserve original line numbers through masking (replace masked text with blanks/newlines, never delete lines).

## Pitfalls this dataset actually contains
| Trap | Where | Required behaviour |
|---|---|---|
| Binary/NUL, empty file | `scratch.md`, `2026-09-09-notes-final-v2.md` | Skip with reason; never raise |
| CRLF, em dash `—` | `2026-10-02-finance-sync.md` | Normalise newlines; read as UTF-8 |
| `[X]`, `*`/`+` bullets, nested items | `10-02`, `09-30-q4-offsite` | All are items |
| Quoted/fenced/commented checkboxes | `09-21`, `10-09` | Not items |
| No `## Action items` heading | `09-30-q4-offsite` | Items collected anywhere |
| `by 10%` | `10-02` | Not a date; due = the later `by 2026-10-09` |
| `from 9 Oct`, `for Saturday 10 Oct`, `on 2026-10-14` | `09-29`, `10-06` | Not due dates (only `by`/`due`) |
| `Rahul to review Anita's PR` | `10-07` | Owner = leading name only |
| Title containing `:` | `09-21` | Title = everything after first `Meeting:` |
| `Priya N.` / `@anita:` / `Anita & Rahul` / `Lena (with Priya)` | several | Owner words split into names; resolution is **not** done here |
| `Date: sometime last week` | `10-03` | Fallback to filename date, warn |
| No date anywhere | `untitled.md` | Keep file; relative dues left NULL |

## Working rules
- Parsing never consults the DB or other files; owner *resolution* belongs to `owners.py`. Output owner names exactly as written.
- Never guess: unresolved ⇒ `due_date=None`, keep `due_raw`. No new date phrases beyond `04` §B2 without a spec change.
- Date math takes the meeting date as a parameter; weekday arithmetic is tested with real calendar dates (2026-09-01 is a Tuesday; 2026-10-10 a Saturday).
- A new input format = spec first (`spec-writer`), then a fixture, then code. Add a failing test for any new messy-input bug before fixing it (`testing`).
- Return warnings as data (`ParsedNote.warnings`), formatted by the CLI per `specs/06`; don't print from parsing.
