# 03 – Markdown Parsing Rules

Pipeline per file: **read → classify → header/date/attendees → mask → extract checkbox lines → split owner/task/due**. Owner and due resolution are in `04`.

## 3.1 Reading & file classification
- **FR-PAR-1** Decode as UTF-8 (a leading BOM is tolerated and dropped). Normalize `\r\n` and `\r` to `\n`.
- **FR-PAR-2** Skip with reason `not valid UTF-8 text` if decoding fails **or** the content contains a NUL (`\x00`). (`scratch.md`)
- **FR-PAR-3** Skip with reason `empty file` if zero bytes or whitespace-only. (`2026-09-09-notes-final-v2.md`)
- **FR-PAR-4** A `.md` file that is readable, non-empty and has at least one extractable action item is **kept even if it has no header, no date and no attendees** (D7). It is stored with `meeting_date = NULL`, `date_source = none` and processed with the same rules; only information that can be identified **confidently** is filled in, everything else stays empty.
- **FR-PAR-5** A readable, non-empty file with **no** extractable items is still recorded as a meeting (if it has a date) and reports `0 action items`; with no date and no items it is skipped as `no action items and no meeting date`.

## 3.2 Header fields (case-insensitive keys)
Two supported layouts; if both exist, front matter wins.

**A. Plain header** (lines before the first `##` heading)
```
# Meeting: <title>
Date: <date>
Attendees: <name>, <name>, …
```
**B. YAML front matter** (file begins with a line `---` and has a closing `---`)
```
---
title: Team standup
date: 2026-09-16
attendees: [Anita Desai, Lena Fischer, Meera Iyer]
---
```
- **FR-PAR-6** Title = everything after the first `Meeting:` on the H1 line (so `Incident review: billing double-charge` stays whole). Missing ⇒ NULL (not an error).
- **FR-PAR-7** Attendees: split on commas, trim, drop empties, de-duplicate case-insensitively. Front-matter form: strip surrounding `[ ]` and optional quotes. Missing/empty ⇒ `has_attendees=0`, warning.
- **FR-PAR-8** Only key/value forms above are recognised. No other YAML is interpreted (no nested keys, no multi-line lists).

## 3.3 Meeting date
Accepted body formats (case-insensitive months, optional leading weekday and comma):
`2026-09-01` · `9 September 2026` · `Monday, 14 September 2026` · `September 9, 2026`
- **FR-PAR-9** Precedence: body/front-matter date → filename prefix `^\d{4}-\d{2}-\d{2}`.
- **FR-PAR-10** Body date present but unparseable (`sometime last week`) and filename date exists ⇒ use filename, `date_source=filename`, warning. (`2026-10-03-sales-pipeline.md`)
- **FR-PAR-11** Body and filename both valid but different ⇒ body wins, warning naming both.
- **FR-PAR-11b (D7)** Neither body nor filename gives a date ⇒ `meeting_date` NULL. Consequences, applied in `04`: relative due dates (`Friday`, `tomorrow`, `EOD`) and day-month dates without a year are **left empty** (raw text kept in `due_raw`); full ISO dates (`2026-10-14`) still resolve. A file-level warning is printed in the format:
  ```
  WARNING: untitled.md has no identifiable meeting date.
  Extracted 2 action items.
  - 0 items have a valid due date.
  - 2 items have unknown due dates.
  ```
  "Unknown" = no due phrase **or** a due phrase that could not be resolved.
- **FR-PAR-12** A date that parses to an impossible calendar date (`2026-02-30`) counts as unparseable.
- A stated weekday that contradicts the date is ignored (no warning in MVP).

## 3.4 What is an action item
- **FR-PAR-13** Candidate line regex (after masking, per line):
  `^\s*[-*+]\s+\[( |x|X)\]\s+(?P<text>\S.*)$`
  - Bullet may be `-`, `*`, `+`; any indentation (nested items are ordinary items; no parent/child link is kept).
  - `x`/`X` ⇒ done, space ⇒ open.
- **FR-PAR-14** Items are collected **anywhere** in the file, not only under `## Action items` (the offsite note has no such heading).
- **FR-PAR-15** Checkbox with empty text ⇒ ignored with warning.
- **FR-PAR-16** Items are never inferred from prose.

### Masked (ignored) regions – applied before FR-PAR-13
| Region | Rule | Fixture example |
|---|---|---|
| Fenced code | lines from a ```` ``` ```` or `~~~` opener to its closer (unclosed fence masks to EOF, with warning) | `2026-10-09-security-review.md` template block |
| HTML comment | `<!-- … -->`, may span lines | `2026-10-09` "buy hardware tokens" |
| Blockquote | line starts (after spaces) with `>` | `2026-09-21` quoted refund line |

### Additional supported formats (D6 – identifiable formats must not be dropped)
Both become ordinary items (`source_kind` = `action_line` / `table_row`), always **open**, after masking (so inside code fences, comments, blockquotes they're ignored too).

**ACTION lines.** Regex `^\s*(?:[-*+]\s+)?ACTION\s*:\s*(?P<text>\S.*)$`, case-insensitive on `ACTION`. `text` is split into owner/task/due exactly like checkbox text (3.5). Example: `ACTION: Karan to circulate the offsite summary tomorrow` ⇒ owner Karan Joshi, due = meeting date + 1 (a trailing bare expression counts as due, FR-DUE-1b).

**Table rows.** A table is recognised when a header row (cells separated by `|`) contains cells named `Owner` and `Action` (case-insensitive, any order; optional `Due` / `Due date` column; other columns ignored), followed by a separator row (`|---|---|`). Every following row until the first non-`|` line is an item:
- `Owner` cell ⇒ owner words (same resolution as `04`; may hold `A & B`).
- `Action` cell ⇒ task (no `X to` prefix expected; if it has one it is kept as part of the task).
- `Due` cell ⇒ due expression: the same expressions as `04` §B2 **without** needing `by`.
- Rows with an empty `Action` cell are ignored with a warning; an empty `Owner` cell ⇒ unassigned.
- `raw_text` = the whole row.
- A table without both `Owner` and `Action` headers is not interpreted.

Out of scope even now: `TODO:` lines, `[ ]` without a bullet, numbered checklists, Status columns, prose commitments (D6 limits to formats actually present in the notes).

## 3.5 Splitting a line into owner / task / due
Given `text` (from a checkbox or ACTION line; table rows use their cells instead):
1. **Owner prefix** (first match wins):
   - `@handle:` / `@handle ` at start ⇒ owner words = handle (`@anita: audit…`).
   - else text up to the **first standalone word `to`**, if that prefix is 1–6 words ⇒ owner words. (`Priya to send…`, `Anita & Rahul to agree…`, `Lena (with Priya) to collect…`.)
   - else no owner ⇒ `owner_kind=unassigned`, task = whole text, warning `no owner found`.
2. **Task** = text after `to ` (or after the `@handle:`).
3. **Due clause** extraction (rules in `04` §Due): the matched `by <date-phrase>` / `due <date-phrase>` is removed from the task; leftover dangling separators (` — `, trailing punctuation) trimmed. Everything else stays: `Sam to cut cloud costs by 10% — proposal by 2026-10-09` ⇒ task `cut cloud costs by 10% — proposal`.
4. `raw_text` always keeps the original untouched.

## 3.6 Edge cases
| Case | Behavior |
|---|---|
| Item text mentions another person (`Rahul to review Anita's PR`) | owner = leading owner only (Rahul); Anita stays in task text |
| `Everyone to…`, `Team to…` | owner_kind `group` |
| `Someone to…`, `TBD to…` | owner_kind `unassigned` |
| Owner prefix longer than 6 words | not treated as owner; unassigned + warning |
| Tab indentation / trailing spaces / CRLF | tolerated |
| Several owners (`Anita & Rahul to…`, `Lena (with Priya) to…`) | one item, **all** owners stored (`02` item_owners); see `04` |
| `ACTION:` inside a blockquote/code/comment | ignored (masked) |
| Table row whose Owner cell is `Anita`, Due `2026-10-09` | item: owner Anita Desai, due 2026-10-09 |
| `- [x]` uppercase `X` | done |
| Numbered list `1. [ ]`, `[ ]` with no bullet, `- []` | **not** items (ignored silently) |
| Same line text twice in one file | two items (`02` item_key `#n`) |
| Heading hierarchy, `## Parking lot`, discussion prose | ignored |

## 3.7 Acceptance criteria
- **AC-PAR-1** `2026-10-02-finance-sync.md` (CRLF, `[X]`, `*` and `+` bullets, em dash) yields 4 items: Karan approve-cloud-spend **done**; Sam cut-cloud-costs open, due 2026-10-09, task `cut cloud costs by 10% — proposal`; Meera pipeline-forecast open; Karan board-slide open, due 2026-10-12.
- **AC-PAR-2** `2026-09-30-q4-offsite.md` yields exactly **9** items: 7 checkbox (including nested `Karan to validate targets…`), 1 `action_line` (`Karan to circulate the offsite summary tomorrow`, owner Karan Joshi, due 2026-10-01, task `circulate the offsite summary`) and 1 `table_row` (Anita Desai, `Refresh the brand kit`, due 2026-10-09). The file has no `## Action items` heading and that is **not** an error; no warnings about unsupported formats.
- **AC-PAR-3** `2026-09-21-incident-review.md` yields 4 items; the quoted `Karan to refund … by Friday` is absent; the real `Karan to refund affected customers` has no due date.
- **AC-PAR-4** `2026-10-09-security-review.md` yields 4 items (MFA, express patch, incident-response doc, `[x]` revoke access); no `Owner to remediate`, no `hardware tokens`.
- **AC-PAR-5** `2026-09-16-standup.md` (front matter) → date 2026-09-16, 3 attendees, 2 items.
- **AC-PAR-6** `2026-09-14-onboarding-flow-design.md` → date 2026-09-14 from `Monday, 14 September 2026`; `2026-09-09-qa-standup.md` → 2026-09-09 from `9 September 2026`.
- **AC-PAR-7** `scratch.md` and the empty file are skipped with distinct reasons and nothing is written for them. `untitled.md` is **kept**: 2 items (`Sam to chase the vendor`, `Priya to send the slides by Friday`), `meeting_date` NULL, both with `due_date` NULL (the second keeps `due_raw="Friday"`), and the undated WARNING block above is printed.
- **AC-PAR-10** `Everyone to submit…` etc. unaffected; a table with header `| Owner | Action |` (no Due) yields rows with no due date; a table with headers `| Name | Task |` yields nothing.
- **AC-PAR-8** `2026-09-18-design-review.md` yields 5 items incl. `@anita: audit colour contrast…` (owner Anita Desai, due 2026-09-21), `Everyone to review…` (group), `TBD to write…` (unassigned).
- **AC-PAR-9** `2026-10-07-standup.md` `Rahul to review Anita's PR by tomorrow`: owner words = `Rahul`, task contains `Anita's PR`, due 2026-10-08.
