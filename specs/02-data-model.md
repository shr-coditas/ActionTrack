# 02 – Data Model & Database

Storage: single SQLite file (stdlib `sqlite3`) **[D11]**. `PRAGMA foreign_keys=ON`. Schema version in `PRAGMA user_version = 1`; a DB with a higher version ⇒ error (FR-DB-6).

## Tables

### `meetings`
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| source_file | TEXT UNIQUE NOT NULL | absolute path |
| file_name | TEXT NOT NULL | basename, for display |
| content_hash | TEXT NOT NULL | SHA-256 of file bytes; skip-if-unchanged |
| title | TEXT NULL | `# Meeting:` / front-matter `title` |
| meeting_date | TEXT **NULL** | ISO date; NULL when no date can be identified (D7) |
| date_source | TEXT NOT NULL | `body` \| `frontmatter` \| `filename` \| `none` |
| has_attendees | INTEGER NOT NULL | 0/1 |
| ingested_at | TEXT NOT NULL | ISO timestamp |

### `people`
`id PK`, `full_name TEXT UNIQUE COLLATE NOCASE`, `first_name`, `last_name` ('' if single token). Created only from attendee lists, never from task text. The global roster = all rows.

### `meeting_attendees`
`(meeting_id FK, person_id FK)`, PK on both.

### `action_items`
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK AUTOINCREMENT | user-facing ID; never reused |
| meeting_id | FK NOT NULL | |
| item_key | TEXT NOT NULL | stable identity within a file; UNIQUE(meeting_id, item_key) |
| source_kind | TEXT NOT NULL | `checkbox` \| `action_line` \| `table_row` |
| line_no | INTEGER | 1-based line in the note (the reference back to the note) |
| raw_text | TEXT NOT NULL | the source text untouched (checkbox text; ACTION text; full table row) |
| owner_names | TEXT NOT NULL | JSON list of owner names **as written**, split per `03` §3.5 / `04` FR-OWN-4, e.g. `["Anita","Rahul"]`, `["Priya N."]`, `["Everyone"]`; `[]` when the line names no owner. The stored fact from which `item_owners` is re-derived (FR-DB-4) |
| task | TEXT NOT NULL | owner prefix and due clause removed |
| due_raw | TEXT NULL | the matched due phrase as written |
| due_date | TEXT NULL | ISO; NULL if none, unresolved, or uncertain |
| status | TEXT NOT NULL | `open` \| `done` |
| done_source | TEXT NULL | `note` (`[x]`) \| `cli` |
| completed_at | TEXT NULL | note: meeting date (NULL if undated); cli: today |
| group_id | INTEGER NULL | duplicate group = id of earliest member (`05`) |
| superseded_by | INTEGER NULL | id of the latest member of the group; NULL on the latest itself |

### `item_owners` (an item has **one or more** owner entries – D10)
| Column | Type | Notes |
|---|---|---|
| item_id | FK NOT NULL | |
| position | INTEGER NOT NULL | 0 = first-named; PK (item_id, position) |
| owner_raw | TEXT NULL | words as written (`Priya N.`, `@anita`, `Everyone`); NULL for `unassigned` with no words |
| kind | TEXT NOT NULL | `person` \| `ambiguous` \| `group` \| `unassigned` \| `unknown` |
| person_id | FK NULL | iff kind=`person` |
| candidates | TEXT NULL | JSON list of person ids iff kind=`ambiguous` |

- `unassigned` = nobody named (`Someone`, `TBD`, no owner found). `unknown` = a name was written but matches nobody on the roster. `group` = `Everyone`, `Team`.
- Every item has ≥ 1 entry.
- An item "belongs to" person P iff it has a `person` entry for P. Ambiguous entries belong to **nobody** until clarified (D5; a future `assign <task-id> <owner>` command would replace the entry — out of MVP).

Derived, **never stored**: `overdue` = `status='open' AND due_date < today`; due state (none / resolved / unresolved = `due_raw` set and `due_date` NULL).

Indexes: `item_owners(person_id)`, `action_items(status, due_date)`, `action_items(group_id)`.

### `item_key`
`sha1( source_kind + "|" + normalized_text + "#" + n )`; `normalized_text` = raw text lowercased, whitespace-collapsed, **checkbox state excluded**; `n` = count of earlier identical keys in the same file. Toggling `[ ]`↔`[x]` keeps identity; editing wording creates a new item and drops the old.

## Re-ingest rules
- **FR-DB-1** File unchanged (hash equal) ⇒ no work on that file.
- **FR-DB-2** File changed ⇒ one transaction: upsert meeting; replace attendees; upsert items by `(meeting_id, item_key)` keeping `id`; delete items whose key vanished.
- **FR-DB-3** Status merge: existing `done_source='cli'` ⇒ stays done. Otherwise status follows the note (`[x]` ⇒ done/`note`; `[ ]` ⇒ open). ACTION lines and table rows are always `open` from the note.
- **FR-DB-4** After every ingest, **all** `item_owners` from all files are re-derived from `action_items.owner_names` plus the meeting's attendees and the current global roster, **without re-reading any note file** (so ingest order never matters: an owner unknown in file 1 can resolve once file 2 adds attendees). `due_date` is computed once at parse time from the note's own text and meeting date (it doesn't depend on the roster) and stored.
- **FR-DB-5** Duplicate links are fully recomputed after every ingest.
- **FR-DB-6** Schema mismatch ⇒ exit 1.
- **FR-DB-7** Meetings whose file disappears are kept.
- **FR-DB-8 (preservation)** No code path deletes an item except FR-DB-2 (its source line no longer exists in a re-ingested file). Duplicate handling only sets `group_id`/`superseded_by`.

## Acceptance criteria
- **AC-DB-1** Fixture ingest ⇒ `meetings` 33 rows, `action_items` 119 rows (117 checkbox + 1 `ACTION:` + 1 table row), `people` 9 rows.
- **AC-DB-2** `date_source`: `2026-09-16-standup.md` = `frontmatter`; `2026-09-09-qa-standup.md` = `body`; `2026-10-03-sales-pipeline.md` = `filename`; `untitled.md` = `none` with `meeting_date` NULL.
- **AC-DB-3** Flip `[ ]`→`[x]`, re-ingest ⇒ same `id`, done, `done_source='note'`.
- **AC-DB-4** CLI `done`, then note flipped back to `[ ]`, re-ingest ⇒ stays done.
- **AC-DB-5** `overdue` appears in no column.
- **AC-DB-6** `2026-09-18` `Anita & Rahul to agree on the component API…` has exactly 2 `item_owners` rows (Anita Desai, Rahul Mehta).
- **AC-DB-7** Ingest `untitled.md` **before** the other notes, then the rest: afterwards its `Sam` entry is `person` (Sam Okafor) — order-independence (FR-DB-4).
- **AC-DB-9** `owner_names` for `2026-09-18` "Anita & Rahul to agree…" is `["Anita","Rahul"]`; for `2026-09-29` "Priya N. to notify…" it is `["Priya N."]`; for "Someone to update the CRM notes" it is `["Someone"]`; for an item with no owner found it is `[]`. Deleting/renaming a note file after ingest does not prevent owner re-resolution (it reads only the DB).
- **AC-DB-8** After ingest, `COUNT(action_items)` equals the number of source lines found, regardless of how many duplicates are linked (FR-DB-8).
