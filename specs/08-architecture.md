# 08 – Architecture (MVP)

Status: **APPROVED** (decisions A1–A6 and the repository/skill choices in §10 are resolved). Implements specs `01`–`07`; introduces no new behaviour. If code and spec disagree, the spec wins until it is changed through the spec process.

## 1. Guiding ideas
1. **Pure core, thin edges.** Parsing, date/owner resolution, duplicate detection and email rendering are pure functions (data in, data out, no I/O, no clock). Only `db`, `ingest`, `gmail` and `cli` touch the outside world.
2. **Store facts, derive interpretations.** What a note literally says (raw line, owner words, due phrase) is stored. Owner entries, duplicate links and "overdue" are *derived* and recomputed after every ingest (FR-DB-4/5), so ingest order never matters and re-running is idempotent.
3. **Nothing hidden, nothing deleted.** Ambiguity, unresolved dates and duplicates are recorded as explicit states, never guessed and never removed (FR-DB-8).
4. **Boring tech.** Python 3.11+, stdlib only (`argparse`, `sqlite3`, `re`, `subprocess`, `hashlib`, `dataclasses`). `pytest` for tests. No ORM, no Markdown library, no dependency injection framework.

## 2. Modules (`src/actiontrack/`)
| Module | Responsibility | Pure? | Specs |
|---|---|---|---|
| `cli.py` | argparse setup, command dispatch, option validation, exit codes, text tables/messages. Contains **no** business logic | no | 01, 06 |
| `errors.py` | `UsageError` (exit 2), `RuntimeFailure` (exit 1) | yes | 06 |
| `models.py` | dataclasses: `ParsedNote`, `ParsedItem`, `OwnerEntry`, `Person`, `IngestReport`, `DraftContent` | yes | 02 |
| `dates.py` | meeting-date parsing; due-phrase finding and resolution (`find_due`, `resolve`) | yes | 03 §3.3, 04 B |
| `parsing.py` | bytes → `ParsedNote` or a skip reason: decode, header/front matter, masking, checkbox/`ACTION:`/table extraction, owner/task/due split | yes | 03 |
| `owners.py` | owner words + attendees + roster → list of `OwnerEntry` | yes | 04 A |
| `duplicates.py` | content tokens, similarity, owner-set key, union-find grouping, current/superseded choice | yes | 05 |
| `db.py` | connect, schema creation, `user_version` check, transactions | no | 02 |
| `repository.py` | all SQL: upsert meeting/items, replace owners, set links, query items, mark done | no | 02 |
| `ingest.py` | orchestrates an ingest run (below) and returns an `IngestReport` | no | 01 §1 |
| `queries.py` | `list` filtering/sorting and overdue computation given `today` | yes (takes rows) | 01 §2 |
| `followup.py` | choose items per person, build subject/body text | yes | 01 §4, 07 |
| `gmail.py` | `create_draft(to, subject, body, runner)`: the **only** place that knows about `claude -p`, the allow-list and the send deny-list | no | 07 |

Dependency direction (arrows = "imports"): `cli → ingest, queries, followup, gmail, repository, db` · `ingest → parsing, owners, duplicates, repository` · `parsing → dates, models` · everything → `models, errors`. **Pure modules never import `db`, `repository`, `gmail`, `cli`, `subprocess`, `sqlite3` or `datetime.date.today`.**

## 3. Data flow

### Ingest
```
folder ──► discover *.md (sorted)
            │ per file
            ▼
   bytes ─► parsing.parse_note ──► ParsedNote | Skip(reason)
            │  (dates.py inside)          │
            │                             └─► report.skipped / warnings
            ▼
   repository.upsert_meeting_and_items   (1 transaction per file, FR-ING-2)
   [stores raw facts: raw_text, owner_names, due_raw, due_date, status]
            │ after ALL files
            ▼
   owners.resolve (all items, current roster)  ──► repository.replace_item_owners
   duplicates.link (all items)                 ──► repository.set_links
            ▼
   IngestReport ──► cli prints summary / warnings
```
### list / done
`cli` → `repository.fetch_items` → `queries.apply_filters(rows, today)` → `cli` renders. `done` → `repository.mark_done` (resolves superseded id → current id).
### followup
`cli` → `repository` (items + owners + earlier mentions) → `followup.build_drafts` (pure; yields `DraftContent` per person) → `--dry-run` prints, else `gmail.create_draft` per draft.

## 4. Markdown ingestion & parsing (see 03)
Line-oriented, no Markdown library (the rules are about *lines*, masking and three bespoke formats; a library would hide exactly the details that matter):
1. Decode/classify (UTF-8, NUL, empty) → skip with reason.
2. Header: front matter or plain `Title/Date/Attendees` lines before the first `##`.
3. Meeting date: body → filename → NULL (D7).
4. **Mask** fenced code, HTML comments (line-count preserving), blockquotes.
5. Single pass over unmasked lines recognising: checkbox, `ACTION:`, table (header+separator+rows).
6. Split owner/task/due; `dates.find_due` removes the due clause.
Output is a `ParsedNote`; nothing in this stage knows about the DB or other files.

## 5. Owners, due dates, duplicates (where each decision lives)
- **Due dates:** resolved in `parsing` via `dates.py` at parse time (depends only on the note's text and meeting date). Unresolvable ⇒ `due_date = NULL`, `due_raw` kept.
- **Owners:** parse stage only extracts *owner names as written* (`["Anita","Rahul"]`). Resolution happens **after all files are stored** in `owners.resolve`, because it needs the global roster. Result: one `OwnerEntry` per name (`person|ambiguous|group|unassigned|unknown`).
- **Duplicates:** `duplicates.link` takes all items (with their owner entries), returns `(group_id, superseded_by)` per item. Rule: same owner set + Jaccard ≥ 0.70 + ≥ 2 content tokens; latest wins. Repository only writes the two columns.

## 6. Storage (see 02)
One SQLite file; tables `meetings`, `people`, `meeting_attendees`, `action_items`, `item_owners`. Plain SQL in `repository.py` with parameter binding, `foreign_keys=ON`, `user_version=1`, one transaction per file and one for the post-pass.
Includes `action_items.owner_names` (JSON list of owner words as written), now defined in `02` (AC-DB-9). It's the stored fact from which `item_owners` is re-derived (FR-DB-4) without re-reading note files.

## 7. Gmail integration (see 07)
`gmail.create_draft(to, subject, body, runner=run_subprocess)`:
1. Builds the instruction + JSON payload (content passed as data) and sends it on **stdin**.
2. Runs `claude -p --allowedTools mcp__claude_ai_Gmail__create_draft --disallowedTools <send/reply/forward tools> --tools "" --output-format json` (all four flags exist in the installed Claude Code 2.1.x `--help`). `--tools ""` removes built-in tools.
3. Parses `DRAFT_ID: <id>` from the JSON `result`; anything else = failure → `RuntimeFailure`, and `cli` prints the draft text.
`runner` is a parameter so tests never spawn `claude`. The deny-list is the single place send-tool names may appear (AC-GML-5).

## 8. Project structure
```
actiontrack-cli/
├── CLAUDE.md                     project context for Claude Code
├── .claude/skills/               spec-writer, architecture-review, markdown-parser, testing, actiontrack-review
├── notes/                        sample input data (READ-ONLY fixture; never edit)
├── notes-analysis.md             findings that motivated the specs
├── specs/                        01–08 + DECISIONS.md  (source of truth)
├── src/actiontrack/              modules listed in §2
├── tests/
│   ├── fixtures/                 small synthetic notes for edge cases
│   ├── test_dates.py  test_parsing.py  test_owners.py  test_duplicates.py     (pure unit tests)
│   ├── test_ingest.py  test_list_done.py  test_followup.py  test_gmail.py     (DB / fake runner)
│   └── test_acceptance_fixture.py    AC-* checks against the real notes/ folder
└── pyproject.toml                    setuptools, console script `actiontrack`, pytest config
```
`pip install -e .[test]` gives the `actiontrack` command; `python -m actiontrack` also works.

## 9. Testing approach
- Pure modules: table-driven unit tests, no DB, no clock (pass `today`/meeting date explicitly).
- Integration: `tmp_path` DB + synthetic notes; fake `runner` for Gmail.
- Acceptance: one test module asserting the AC numbers from the specs against the real `notes/` (33 ingested, 2 skipped, 119 items, 7 ambiguous, …).
- Test names embed spec IDs (`test_ac_dup_1_…`) for traceability.

## 10. Decisions (all approved)
| # | Decision | Rejected alternative |
|---|---|---|
| A1 | Hand-written line parser, no Markdown/YAML library | `markdown-it-py` + `pyyaml` (heavier; doesn't help with masking, ACTION lines or tolerant header rules) |
| A2 | Stdlib `sqlite3` + plain SQL | SQLAlchemy (overkill for 5 tables) |
| A3 | Flat module layout (one file per concern, ~13 files) | sub-packages (`parsing/`, `storage/`…) – unnecessary at this size |
| A4 | Derived data recomputed globally after each ingest | incremental updates (faster, but order-dependent and more bugs) |
| A5 | `owner_names` column in `action_items` (spec `02`) | re-parse files during re-resolution |
| A6 | Prompt via stdin + `--tools ""` in `claude -p` | prompt as argument (long text, quoting issues on Windows) |
| A7 | Project skill for reviews is named `actiontrack-review` (`.claude/skills/actiontrack-review/`), avoiding a clash with the built-in `/code-review` | `code-review` |
| A8 | The project lives in **its own Git repository** rooted at `actiontrack-cli/` (not the user's home-directory repo). `.gitignore` excludes `*.db`, `__pycache__/`, `.pytest_cache/`, `*.egg-info/`, `.venv/`. `notes/` is committed (it is the acceptance fixture) | working inside the home-folder repo |
