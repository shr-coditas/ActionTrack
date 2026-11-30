# 06 – Error Handling

## Principles
1. **Bad input never stops the run.** A malformed note is skipped (or partially parsed with warnings); the rest of the folder is ingested.
2. **Never guess silently.** Anything unresolved (ambiguous owner, unresolved due, fallback date) is stored as such and surfaced as a warning.
3. **Never lose or corrupt data.** One transaction per file; failures roll back that file only.
4. Messages: one line each, to **stderr**, prefixed `error:`, `warn:`, or `skip:`; results go to stdout.

## Exit codes
| Code | Meaning |
|---|---|
| 0 | Success – including warnings, skipped files, and "no items found" |
| 1 | Runtime failure: folder/DB not found or unwritable, unknown item id, unknown owner, Gmail connector failure, schema too new |
| 2 | Usage error: bad/missing argument, invalid option value, ambiguous owner name for `followup` |

## Conditions
### File level (ingest)
| Condition | Severity | Behavior | Message |
|---|---|---|---|
| Zero-byte / whitespace-only `.md` | skip | not stored | `skip: X: empty file` |
| NUL bytes or invalid UTF-8 | skip | not stored | `skip: X: not valid UTF-8 text` |
| No resolvable date (body + filename) | warn | **kept**; `meeting_date` NULL; relative due dates left empty | multi-line block: `WARNING: X has no identifiable meeting date.` / `Extracted N action items.` / `- A items have a valid due date.` / `- B items have unknown due dates.` |
| Undated file with no extractable items | skip | not stored | `skip: X: no action items and no meeting date` |
| Body date unparseable, filename date OK | warn | use filename | `warn: X: Date "sometime last week" not recognised; using filename date 2026-10-03` |
| Body date ≠ filename date | warn | body wins | `warn: X: Date 2026-09-09 differs from filename date 2026-09-10; using Date` |
| No Attendees | warn | roster fallback | `warn: X: no Attendees; owners resolved against all known people` |
| No owner found in item | warn | unassigned | `warn: X:12: no owner found` |
| Owner not in attendees / unknown | warn | roster / `unknown` entry | `warn: X:12: owner "Dave" not in attendee list` |
| Ambiguous owner | warn | stored ambiguous | `warn: X:9: "Priya" is ambiguous (Priya Nair, Priya Shah)` |
| Due phrase recognised but unresolvable | warn | `due_date` NULL | `warn: X:20: due "mid-October" not resolved` |
| Table with Owner/Action header but a row with empty Action cell | warn | row ignored | `warn: X:40: table row has no action text` |
| Unclosed fenced code block | warn | rest of file masked | `warn: X: unclosed code fence from line 14` |
| Empty checkbox text | warn | ignored | `warn: X:8: empty action item` |
| Unexpected exception parsing one file | skip | rolled back | `skip: X: internal error: <type>: <msg>` (exit still 0, but summary counts it as skipped) |
| Non-`.md` file in folder | none | ignored | – |

### Command level
| Condition | Exit | Message |
|---|---|---|
| `ingest` folder missing / not a directory | 1 | `error: folder not found: PATH` |
| DB path unwritable / locked | 1 | `error: cannot open database PATH: <reason>` |
| `list`/`done`/`followup` on non-existent DB | 1 | `error: no database at PATH; run "actiontrack ingest <folder>" first` |
| DB from newer version | 1 | `error: database was created by a newer version of actiontrack` |
| `list --status foo` | 2 | argparse usage text |
| `list --due-before 10/05/2026` | 2 | `error: invalid date "10/05/2026"; use YYYY-MM-DD` |
| `done abc` | 2 | usage text |
| `done 999` | 1 | `error: no item with id 999` |
| `followup` unknown owner | 1 | `error: no person named "Dave"` |
| `followup` with neither `<owner>` nor `--all`, or both | 2 | usage text |
| `followup --all --to X` | 2 | `error: --to cannot be used with --all` |
| `followup --to bad` | 2 | `error: invalid email address` |
| `followup Priya` (matches 2 people) | 2 | `error: "Priya" matches Priya Nair, Priya Shah; use the full name` |
| `claude` CLI missing / not authenticated / Gmail connector unavailable / timeout / no draft id returned | 1 | `error: could not create Gmail draft: <reason>` + draft printed to stdout (`--all`: continue, exit 1 at end) |

## Not handled in MVP (documented behavior)
Concurrent ingests on the same DB (SQLite lock error ⇒ exit 1) · symlink loops · files > 5 MB (parsed normally) · locale-specific date formats · non-UTF-8 legacy encodings (skipped).

## Acceptance criteria
- **AC-ERR-1** Fixture ingest prints exactly 2 `skip:` lines (empty file, `scratch.md`), the undated-file WARNING block for `untitled.md` (`Extracted 2 action items.`, `0 items have a valid due date`, `2 items have unknown due dates`), a `warn:` for `2026-10-03-sales-pipeline.md` (date fallback), a `warn:` for `2026-09-23-standup.md` (no attendees), **no** warnings about the offsite `ACTION:`/table items, and exits 0.
- **AC-ERR-2** `scratch.md` never raises an uncaught exception, regardless of Python's decoder.
- **AC-ERR-3** A folder containing one corrupted file and one good file ingests the good one and exits 0.
- **AC-ERR-4** Every row in the table above has a test that asserts exit code and message prefix.
- **AC-ERR-5** Any uncaught exception at top level is converted to `error: unexpected failure: …`, exit 1 (no traceback by default; full traceback with env `ACTIONTRACK_DEBUG=1`).
