# 04 – Owner & Due-Date Resolution

## Part A – Owner resolution

Input: `owner_raw` (from `03` §3.5), the meeting's attendee list, the global roster (`people`).
Output: one or more **owner entries** per item (`item_owners`, `02`), each with `kind` ∈ `person | ambiguous | group | unassigned | unknown` plus `person_id` or `candidates`.

### Normalizing owner words
- **FR-OWN-1** Strip a leading `@`; lowercase for comparison.
- **FR-OWN-2** Detect a trailing initial: `Priya N.` ⇒ first=`priya`, initial=`n`.
- **FR-OWN-3** Group words (case-insensitive): `everyone`, `everybody`, `all`, `team`, `we` ⇒ `group`. Unassigned words: `someone`, `somebody`, `tbd`, `nobody`, `unassigned`, `?` ⇒ `unassigned`.
- **FR-OWN-4 (D10)** Compound owners: `A & B`, `A and B`, `A, B`, `A (with B)` ⇒ the owner words are split into separate names, each resolved **independently** with the algorithm below; **every** resolved person is stored as an owner of the item (`position` 0 = first-named). The item then appears in each owner's `list --owner` results and each owner's follow-up. A name that fails to resolve becomes its own `ambiguous`/`unknown` entry without affecting the others. No warning is raised for multiple owners.

### Resolution algorithm (single person word `F`, optional initial `I`)
1. **Candidates in this meeting** = attendees whose first name = `F` (and last name starts with `I`, if given).
   - exactly 1 ⇒ `person`.
   - ≥ 2 ⇒ `ambiguous` (candidates = those people).
2. If step 1 found **0** candidates:
   - Meeting has **no attendee list**, or `F` isn't among its attendees ⇒ use the **global roster** with the same filter.
     - exactly 1 ⇒ `person`, warning `owner X not in attendee list; resolved via roster` (or `…no attendee list…`).
     - ≥ 2 ⇒ `ambiguous`.
     - 0 ⇒ kind `unknown` (name kept in `owner_raw`), warning `unknown owner X`.
3. A full name in the owner words (`Priya Nair to…`) matches roster exactly and is always `person`.

Never resolve by guessing, "team heuristics", or by the neighbouring line (e.g. `Priya N.` right after bare `Priya` in `2026-10-08` is **not** used to infer).

### Ambiguous items
- Stored (**the task is never dropped**) with an `ambiguous` entry, candidate ids kept, shown as `Priya (ambiguous: Nair/Shah)`. It is **not assigned to anyone** until clarified (D5).
- Matched by `list --owner <first name>` only; excluded from every `followup` (a notice reports it). Resolving them needs a future `actiontrack assign <task-id> <owner>` command, which is **out of MVP scope**.

### Acceptance criteria
- **AC-OWN-1** `2026-09-01` `Priya to send the revised quote…` ⇒ Priya Nair; `Rahul to set up staging…` ⇒ Rahul Mehta.
- **AC-OWN-2** `2026-09-03` `Rahul to review the schema mapping doc…` ⇒ Rahul Verma; `Priya to draft the test plan…` ⇒ Priya Shah (only one of each attends).
- **AC-OWN-3** `2026-09-08` `Priya N. to send revised quote…` ⇒ Priya Nair. `2026-09-29` `Priya S. to run the invoice rounding tests…` ⇒ Priya Shah.
- **AC-OWN-4** Ambiguous exactly in these lines (plus `untitled.md`'s `Priya to send the slides by Friday`): `2026-09-17` "Priya to sign off the cutover checklist"; `2026-10-08` "Priya to circulate the go/no-go summary"; `2026-09-30-q4-offsite` "Priya to own the hiring plan" and "Rahul to prepare the architecture overview"; `2026-10-07` "Rahul to review Anita's PR". Plus `2026-09-23-standup` "Rahul to rebase the feature branch" (no attendee list, roster has two Rahuls). No other line in the fixture is ambiguous, so **7 ambiguous items** in total (with `untitled.md`).
- **AC-OWN-5** `2026-09-23-standup.md` (no attendees): `Sam to rotate…` ⇒ Sam Okafor via roster (warning); `Rahul to rebase…` ⇒ ambiguous (Mehta/Verma).
- **AC-OWN-6** `Everyone to submit their Q4 goals by 7 Oct` ⇒ group; `Someone to update the CRM notes`, `TBD to write…` ⇒ unassigned.
- **AC-OWN-7** `Anita & Rahul to agree on the component API by Wednesday` (`2026-09-18`) ⇒ **two** owners: Anita Desai and Rahul Mehta; due 2026-09-23 (Friday meeting → next Wednesday). Item appears in both people's `list --owner` and follow-ups.
- **AC-OWN-8** `Lena (with Priya) to collect user feedback…` ⇒ owners Lena Fischer and Priya Nair (only Priya present).
- **AC-OWN-9** `untitled.md` ingested **alone** into an empty DB: `Sam` ⇒ `unknown` (warning); `Priya` ⇒ `unknown`. After the rest of the fixture is ingested: `Sam` ⇒ Sam Okafor (unique in roster), `Priya` ⇒ `ambiguous` (Nair/Shah).

---

## Part B – Due-date resolution

Input: text of the item, meeting date `M` (ISO), meeting weekday. Output: `due_raw`, `due_date` or NULL.

### B1. Finding the due phrase
- **FR-DUE-1** A due phrase is introduced by the word `by` or `due` followed by a **recognized date expression** (table B2). Matching is case-insensitive and picks the **last** such occurrence in the line.
- **FR-DUE-2** `by` followed by something that is not a recognized expression is **not** a due date (`cut cloud costs by 10%` – `10` followed by `%`). 
- **FR-DUE-1b (decision I1)** If a line has no `by`/`due` phrase, a recognized expression (table B2) at the **very end** of the task (trailing `.,;!` ignored) is also a due phrase, e.g. `circulate the summary tomorrow`. It is **not** accepted when the word immediately before it is `from`, `on`, `for`, `until`, `till`, `since`, `at`, `in`, `of`, `after`, `before`, `than` or `to`, nor when it is the whole task. If the earliest trailing match is blocked, nothing later in it (e.g. `10 Oct` inside `Saturday 10 Oct`) is accepted. An explicit `by`/`due` phrase always takes precedence.
- **FR-DUE-3** Words `from`, `on`, `for`, `until` don't introduce a due date. So `freeze invoice edits from 9 Oct`, `schedule cutover for Saturday 10 Oct`, `demo the portal to Acme on 2026-10-14` have **no** due date (`due_raw` NULL).
- **FR-DUE-4** If `by`/`due` is followed by something that **looks** date-like but is not in the table (`by mid-October`, `by end of Q3`) ⇒ `due_raw` kept, `due_date` NULL ("unresolved").
- **FR-DUE-5** In `ACTION:` lines the same rules apply as for checkbox text. In table rows the `Due` cell is parsed as a bare expression (no `by` needed).

### B2. Recognized expressions and rules (`M` = meeting date)
| Expression (case-insens.) | Example | Resolves to |
|---|---|---|
| ISO date | `2026-09-14` | that date |
| `D Mon[th]` | `10 Sep`, `15 October` | that day; year = see B3 |
| `Mon[th] D[st\|nd\|rd\|th]` | `Oct 3rd`, `Oct 5th` | that day; year = B3 |
| `Weekday D Mon` | `Wed 16 Sep` | that day (weekday not validated) |
| `Weekday` (full or 3-letter: `Mon`, `Wed`) | `Friday` | first such weekday **strictly after** `M` (if `M` is that weekday ⇒ `M`+7) |
| `next Weekday` | `next Tuesday` | that weekday in the **following calendar week** (weeks run Mon–Sun) |
| `tomorrow` | | `M`+1 |
| `EOD` / `today` | | `M` |
| `EOD tomorrow` | | `M`+1 |
| `end of next week` | | Friday of the following calendar week |
| `end of (this) week` | | Friday of `M`'s week (if `M` is Sat/Sun ⇒ next Friday) |
| `end of (the) month` | | last day of `M`'s month |
Anything else ⇒ unresolved (B1 FR-DUE-4) or no due.

### B2b. Undated meetings (D7)
- **FR-DUE-5b** When the meeting date is NULL, any expression that needs `M` (weekday names, `next X`, `tomorrow`, `EOD`, `end of …`) **and** any day-month date without a year is **left unresolved**: `due_raw` kept, `due_date` NULL. Full ISO dates resolve normally. Never guess a date.

### B3. Year inference for dates without a year
- **FR-DUE-6** Choose, among year−1, year, year+1 (year of `M`), the candidate **closest to `M`**. (Gives `10 Sep` in a Sep-2026 meeting ⇒ 2026-09-10; `5 Jan` in a Dec-2026 meeting ⇒ 2027-01-05.)
- **FR-DUE-7** Impossible dates (`31 Nov`) ⇒ unresolved.

### Edge cases
- A resolved due date earlier than `M` is allowed and stored (no error).
- Meeting weekday matters: `by Friday` in a Friday meeting ⇒ next week's Friday **[DECISION D9]**.
- A line with two due phrases uses the last (`Sam … by 10% — proposal by 2026-10-09` ⇒ 2026-10-09).
- Due-date inheritance across duplicates: see `05`.
- Date in `2026-10-03-sales-pipeline.md` uses the filename date as `M` (a Saturday ⇒ `by Friday` = 2026-10-09).

### Acceptance criteria (meeting date → expected due)
| ID | File / line | Expected |
|---|---|---|
| AC-DUE-1 | `09-01` "…Acme by Friday" (Tue) | 2026-09-04 |
| AC-DUE-2 | `09-03` "by 10 Sep" | 2026-09-10 |
| AC-DUE-3 | `09-03` "…by Monday" (Thu) | 2026-09-07 |
| AC-DUE-4 | `09-03` "by end of next week" (Thu) | 2026-09-11 |
| AC-DUE-5 | `09-10` "by tomorrow" (Thu) | 2026-09-11 |
| AC-DUE-6 | `09-14` "by Wed 16 Sep" | 2026-09-16 |
| AC-DUE-7 | `09-21` "by EOD tomorrow" (Mon) | 2026-09-22 |
| AC-DUE-8 | `09-30-q4-offsite` "by Oct 3rd" / "by Oct 5th" / "due 15 October" / "by 7 Oct" | 2026-10-03 / 10-05 / 10-15 / 10-07 |
| AC-DUE-9 | `09-30-q4-offsite` "Sam to propose the on-call rotation by mid-October" | `due_raw="mid-October"`, `due_date` NULL, listed as `[mid-October]`, never overdue |
| AC-DUE-10 | `10-05` "by next Tuesday" (Mon) | 2026-10-13 |
| AC-DUE-11 | `09-29` "freeze invoice edits from 9 Oct"; "schedule cutover for Saturday 10 Oct" | no due date |
| AC-DUE-12 | `10-06` "demo the portal to Acme on 2026-10-14" | no due date |
| AC-DUE-13 | `10-02` "cut cloud costs by 10% — proposal by 2026-10-09" | 2026-10-09 (the `10%` is not a date) |
| AC-DUE-14 | `10-03-sales-pipeline` "chase Orbit Labs by Friday" (filename date Sat 10-03) | 2026-10-09 |
| AC-DUE-15 | `09-18` "@anita … by Mon" (Fri 09-18) | 2026-09-21 |
| AC-DUE-16 | A synthetic note dated 2026-12-30 with "by 5 Jan" | 2027-01-05 |
| AC-DUE-17 | A synthetic Friday-dated note with "by Friday" | meeting date + 7 |
| AC-DUE-18 | `untitled.md` "send the slides by Friday" (no meeting date) | `due_raw="Friday"`, `due_date` NULL |
| AC-DUE-19 | Synthetic undated note with "by 2026-11-02" | 2026-11-02 |
| AC-DUE-20 | `09-30-q4-offsite` ACTION line "…circulate the offsite summary tomorrow" (Wed, bare `tomorrow`) | 2026-10-01, `due_raw="tomorrow"`, task `circulate the offsite summary` (FR-DUE-1b) |
| AC-DUE-23 | `send the deck Friday`, `finish the audit 10 Sep` (bare trailing) | next Friday / 10 Sep of the meeting year |
| AC-DUE-24 | `from 9 Oct`, `for Saturday 10 Oct`, `on 2026-10-14`, `until Friday`, `to Friday`, `tomorrow is a holiday` | no due date (blocker word before the expression, or expression not at the end) |
| AC-DUE-21 | `09-30-q4-offsite` table row, Due cell `2026-10-09` (no `by`) | 2026-10-09 |
| AC-DUE-22 | `09-18` "Anita & Rahul … by Wednesday" (Fri) | 2026-09-23 |
