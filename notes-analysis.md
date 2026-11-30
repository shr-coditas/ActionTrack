# ActionTrack – Input Data Analysis

Scope: every file in `notes/` (36 files: 33 `.md` meeting notes, 1 `.txt`, 2 odd `.md` files, 1 empty file, 1 binary file). Read in full; no application code written.
Meeting dates run 2026-09-01 → 2026-10-14.

**Weekday checks done:** 2026-09-01 is Tuesday, 2026-09-14 Monday, 2026-10-09 Friday, 2026-10-10 **Saturday**, 2026-10-03 **Saturday**. Relative due dates ("by Friday") can only be resolved against the meeting's `Date`, so a missing/invalid date breaks them.

---

## 1. File inventory & health

| Category | Files | Count |
|---|---|---|
| Well-formed, "standard" template (`# Meeting:` / `Date:` / `Attendees:` / `## Action items`) | most of the rest | ~26 |
| Front-matter variant | `2026-09-16-standup.md`, `2026-09-30-standup.md` | 2 |
| Structurally unusual but parseable | `2026-09-30-q4-offsite.md`, `2026-09-18-design-review.md`, `2026-10-02-finance-sync.md` | 3 |
| Contains "fake" action items (must be ignored) | `2026-09-21-incident-review.md`, `2026-10-09-security-review.md` | 2 |
| **Malformed / not a meeting note** | `2026-09-09-notes-final-v2.md`, `scratch.md`, `untitled.md`, `2026-09-19-offsite-draft.txt`, `2026-10-03-sales-pipeline.md` (bad date), `2026-09-23-standup.md` (no attendees) | 6 |

### Malformed files (details)

| File | Problem | Evidence |
|---|---|---|
| `2026-09-09-notes-final-v2.md` | **0 bytes.** Completely empty. Name suggests it should be real notes ("final v2"). | (empty) |
| `scratch.md` | **Binary garbage**, not text. Starts with bytes `00 01 02 FF FE`, then `# Meeting`, NUL bytes, `Date: ` + invalid UTF-8 (`C3 28`), then a PNG header (`89 PNG\r\n\x1a\n`) followed by a 0x80–0xFF byte ramp. Reading as UTF-8 will throw or yield mojibake. A naive "contains `# Meeting`" check would wrongly match it. | `\0\1\2ÿþ# Meeting\0\0Date: Ã(\n‰PNG…` |
| `untitled.md` | No `# Meeting:` header, no `Date:`, no `Attendees:`, no `## Action items` heading. Two checkbox lines only; self-describes as headerless. No date ⇒ "by Friday" unresolvable; no attendees ⇒ "Priya" unresolvable. | `- [ ] Sam to chase the vendor` / `- [ ] Priya to send the slides by Friday` / `no header, no date, no attendees` |
| `2026-09-19-offsite-draft.txt` | Wrong extension (`.txt`) **and** self-declares it is not a meeting note, yet contains a checkbox. | `Draft agenda for the offsite. Not a meeting note.` / `- [ ] Book the venue` |
| `2026-10-03-sales-pipeline.md` | `Date:` is prose, not a date. File name says 2026-10-03 (a Saturday), body says "sometime last week". Also has no `## Discussion` section. | `Date: sometime last week` |
| `2026-09-23-standup.md` | No `Attendees:` line at all (header otherwise normal). Owners "Rahul" and "Sam" must be guessed. | `Date: 2026-09-23` → straight to `## Discussion` |

Other file-level quirks (not malformed, but parsers must tolerate them):
- **CRLF line endings** in `2026-10-02-finance-sync.md` only (every line ends `^M`). Regexes anchored with `$` or `\s*$` handle this; naive `== "## Action items"` comparisons won't.
- **Non-ASCII em dash (—)** in `2026-09-08-quote-portal-weekly.md` and `2026-10-02-finance-sync.md` (`…to Acme — by Friday`, `…by 10% — proposal by 2026-10-09`). The em dash separates the task from the due date; the encoding must be UTF-8.
- **No BOMs** found in any file.
- **Title ≠ filename** in places: `2026-10-05-onboarding-retro.md` has title "Onboarding flow checkpoint"; `2026-09-09-qa-standup.md` has title "QA and billing standup". Don't derive meeting title from filename.
- **Files are dated by name *and* by `Date:`**; they agree everywhere except `2026-10-03-sales-pipeline.md`.
- Missing sections: `2026-10-03` and `untitled.md` have no `## Discussion`; `2026-09-30-q4-offsite.md` has **no `## Action items` heading** at all (see §5).

---

## 2. Meeting dates

Seven different representations:

| Format | Example | File |
|---|---|---|
| ISO in `Date:` line (dominant) | `Date: 2026-09-01` | most files |
| Day-month-name with full month | `Date: 9 September 2026` | `2026-09-09-qa-standup.md` |
| Weekday + long date | `Date: Monday, 14 September 2026` | `2026-09-14-onboarding-flow-design.md` |
| YAML front matter, lowercase key | `date: 2026-09-16` | `2026-09-16-standup.md`, `2026-09-30-standup.md` |
| Vague prose | `Date: sometime last week` | `2026-10-03-sales-pipeline.md` |
| Absent | (no date line) | `untitled.md`, `scratch.md` (corrupt), `.txt` draft |
| Filename only | `2026-09-23-standup.md` etc. | all – a usable **fallback** where the body date is bad |

Takeaways: parse the date with several formats; fall back to the filename prefix `YYYY-MM-DD`; flag (don't guess) when neither exists.

---

## 3. Attendees

| Format | Example | File |
|---|---|---|
| `Attendees:` line, comma-separated full names (dominant) | `Attendees: Priya Nair, Rahul Mehta, Anita Desai, Sam Okafor` | most |
| YAML flow list | `attendees: [Anita Desai, Lena Fischer, Meera Iyer]` | `2026-09-16-standup.md`, `2026-09-30-standup.md` |
| Missing | — | `2026-09-23-standup.md`, `untitled.md` |
| Only two people | `Attendees: Meera Iyer, Lena Fischer` | `2026-10-03`, `2026-10-10` |
| Whole company (9) | `Priya Nair, Rahul Mehta, Anita Desai, Sam Okafor, Meera Iyer, Karan Joshi, Lena Fischer, Priya Shah, Rahul Verma` | `2026-09-30-q4-offsite.md` |

Full roster discovered (9 people, but only 7 distinct first names):
**Priya Nair, Priya Shah, Rahul Mehta, Rahul Verma, Anita Desai, Sam Okafor, Meera Iyer, Karan Joshi, Lena Fischer.**

Notes:
- Action items name people by **first name only** ("Rahul to…"); the attendee list is the only source of surnames.
- Attendees are not always the people who own tasks: `2026-09-18` assigns `@anita`; `2026-09-10` assigns "Lena" who is listed — fine; but `2026-09-30-standup.md` attendees are Priya Nair, Sam Okafor, Karan Joshi and its tasks are Karan and Priya — consistent. I found **no case of an owner who isn't an attendee** (except unresolved ones in the next section).
- Name-order is always "First Last"; no email addresses, no roles.

---

## 4. Same-first-name problem (Priya ×2, Rahul ×2)

Two Priyas (**Nair**, **Shah**) and two Rahuls (**Mehta**, **Verma**). They belong to two different "teams" and almost never meet:

| Stream | Priya | Rahul |
|---|---|---|
| Quote portal (`quote-portal-*`, kickoff, `2026-09-02/-18/-30-standup`, `2026-10-06`) | **Nair** | **Mehta** |
| Billing / QA / onboarding / security / incident (`billing-*`, `qa-*`, `onboarding-*`, `incident-review`, `security-review`) | **Shah** | **Verma** |

So **attendee-list disambiguation resolves most cases** (if exactly one Priya/Rahul attended, it is that person). Cases by difficulty:

### 4a. Resolvable from the attendee list (only one candidate present)
- `2026-09-03-billing-migration-sync.md`: attendees `Karan Joshi, Sam Okafor, Rahul Verma, Priya Shah` → "Rahul to review…" = Verma, "Priya to draft the test plan…" = Shah.
- `2026-09-01-quote-portal-kickoff.md`: `Priya Nair, Rahul Mehta` → "Priya to send the revised quote" = Nair, "Rahul to set up staging" = Mehta.
- `2026-09-02-standup.md`: only `Rahul Mehta` present → Mehta.
- `2026-09-14-onboarding-flow-design.md`, `2026-09-24`, `2026-10-05`, `2026-09-21-incident-review`, `2026-09-25-qa-sync`, `2026-10-09-security-review`, `2026-10-12-billing-post-cutover`: `Priya Shah`/`Rahul Verma` only.
- `2026-09-30-standup.md`: only `Priya Nair` → "Priya to share the Q4 roadmap draft" = Nair.

### 4b. Explicitly disambiguated by the author
- `2026-09-08-quote-portal-weekly.md`: `Priya N. to send revised quote to Acme — by Friday`
- `2026-09-29-billing-cutover-planning.md`: `Priya S. to run the invoice rounding tests by Thursday` and `Priya N. to notify customers about the maintenance window by 2026-10-05`
- `2026-10-08-billing-go-no-go.md`: `[x] Priya N. to notify customers…`

⚠ Initial forms: `Priya N.` (Nair) and `Priya S.` (Shah) – match the initial against attendee surnames. No initial is ever used for Rahul.

### 4c. **Genuinely ambiguous** (both people present, bare first name)
| File | Line | Candidates |
|---|---|---|
| `2026-09-17-billing-migration-sync.md` (attendees include **both** Priya Shah and Priya Nair) | `Priya to sign off the cutover checklist by Monday` | Shah or Nair |
| `2026-09-30-q4-offsite.md` (all nine present) | `Priya to own the hiring plan for the two QA roles` | Shah or Nair – prose says *"both Priyas were in the room when this came up and both nodded"* |
| `2026-09-30-q4-offsite.md` | `Rahul to prepare the architecture overview by Friday` | Mehta or Verma – prose says *"it is unclear which Rahul meant"* |
| `2026-10-07-standup.md` (attendees `Rahul Mehta, Rahul Verma, Anita Desai`) | `Rahul to review Anita's PR by tomorrow` | Mehta or Verma (no hint) |
| `2026-10-08-billing-go-no-go.md` (both Priyas present) | `Priya to circulate the go/no-go summary by EOD` | Shah or Nair (note the *next* line is explicitly `Priya N.`, which implies bare `Priya` ≠ N. here, i.e. probably Shah – an inference, not a fact) |
| `2026-09-17` same pattern | `Priya to sign off…` | – |

### 4d. Unresolvable because there is **no attendee list**
- `2026-09-23-standup.md`: "Rahul to rebase the feature branch…" (Mehta or Verma? the other quote-portal-team context suggests Mehta, but not stated), "Sam to rotate…" (only one Sam, so fine).
- `untitled.md`: "Priya to send the slides by Friday".

### 4e. Cross-meeting identity leakage risk
A tool that normalises owner to first name ("Priya") would **merge two different people's work**: e.g. billing "Priya to write acceptance tests…" (Shah) and quote-portal "Priya to send revised quote" (Nair). Same for Rahul: Mehta (portal) vs Verma (billing). First name alone must never be the owner key.

Also: `2026-09-18-design-review.md` has `Lena (with Priya) to collect user feedback…` where the attendees are `Priya Nair` only (no Shah) → Nair.

---

## 5. How action items are written

### 5a. Checkbox syntax (the main one)
| Syntax | Example | Where |
|---|---|---|
| `- [ ]` open | `- [ ] Priya to send the revised quote to Acme by Friday` | almost all |
| `- [x]` done (lowercase) | `- [x] Rahul to set up the staging environment` | many |
| `- [X]` done (**uppercase**) | `- [X] Karan to approve the Q4 cloud spend` | `2026-10-02-finance-sync.md` |
| `* [ ]` asterisk bullet | `* [ ] Sam to cut cloud costs by 10% — proposal by 2026-10-09` | `2026-10-02`, `2026-09-30-q4-offsite` |
| `+ [ ]` plus bullet | `+ [ ] Meera to share the Q4 pipeline forecast by Wednesday` | `2026-10-02`, `2026-09-30-q4-offsite` |
| **Nested / indented** sub-task | `  - [ ] Karan to validate targets against the budget by Oct 5th` (child of Meera's item) | `2026-09-30-q4-offsite.md` |

### 5b. Non-checkbox action formats (all in `2026-09-30-q4-offsite.md`)
- **Markdown table**: `| Anita | Refresh the brand kit | 2026-10-09 |` under header `| Owner | Action | Due |` — a structured, *columnar* format; owner/due are separate cells.
- **`ACTION:` prefix**: `ACTION: Karan to circulate the offsite summary tomorrow`
- Because the file has **no `## Action items` heading**, actions live under `## Morning: where we are` and `## Afternoon: people and process`, interleaved with prose. A parser restricted to a section called "Action items" would find **zero** items here; one that scans the whole file finds six checkbox items + a table row + an `ACTION:` line.

### 5c. Owner expression
| Pattern | Example | File |
|---|---|---|
| `<First> to <verb> …` (dominant) | `Lena to pull Acme's usage report for the last 6 months by tomorrow` | many |
| `<First> <Initial>. to …` | `Priya N. to send revised quote…` | `2026-09-08`, `2026-09-29`, `2026-10-08` |
| `@handle:` mention | `@anita: audit colour contrast on the dashboard by Mon` | `2026-09-18-design-review.md` |
| Multiple owners with `&` | `Anita & Rahul to agree on the component API by Wednesday` | `2026-09-18` (Rahul = Mehta; attendee list has only one Rahul) |
| Primary + helper | `Lena (with Priya) to collect user feedback on the prototype by 2026-09-25` | `2026-09-18` |
| Group owner | `Everyone to review the prototype before the next review`, `Everyone to submit their Q4 goals by 7 Oct`, `Team to decide on the launch date` | `2026-09-18`, `2026-09-30-q4-offsite`, `2026-10-01` |
| **Unowned** placeholder | `Someone to update the CRM notes`, `TBD to write the design-system changelog` | `2026-09-10`, `2026-09-18` |
| Table column | `\| Anita \| Refresh the brand kit \| 2026-10-09 \|` | `2026-09-30-q4-offsite` |
| Owner as possessive within task | `Rahul to review Anita's PR…` – **the owner is Rahul, Anita is just a noun**; a "first name anywhere" extractor would mis-assign it | `2026-10-07-standup.md` |

Additional gotcha: a task text may **mention other people** (`Anita's PR`, `Lena to share the usage report with Meera`, `Karan to send Acme…`). Owner = the *leading* name only.

### 5d. Status
Only the checkbox (`[ ]` / `[x]` / `[X]`) encodes status; there's no "blocked", "in progress", or "cancelled". There's no explicit ID, priority, or tag on any item.

### 5e. Verb/wording variety
`to <verb>` is almost universal; the object text varies for the same underlying task (e.g. *"send the revised quote to Acme"*, *"send revised quote to Acme — by Friday"*), which matters for duplicate detection (§7).

---

## 6. Due dates

### 6a. Formats seen (counts approximate)
| Kind | Examples |
|---|---|
| ISO date | `by 2026-09-08`, `by 2026-09-14`, `by 2026-10-16` |
| Day + abbreviated month | `by 10 Sep`, `by 7 Oct`, `by 12 Oct`, `by 18 Sep`, `by 23 Oct`, `by 25 Sep`, `by 9 Oct`, `by 15 Oct`, `by 2 Oct` |
| Month-day with ordinal | `by Oct 3rd`, `by Oct 5th` (**month first**, suffix `rd`/`th`) |
| Day + full month | `due 15 October` (`results due 15 October`) |
| Weekday + date | `by Wed 16 Sep` |
| Bare weekday | `by Friday`, `by Monday`, `by Wednesday`, `by Thursday`, `by Mon`, `by Wed`, `Thursday` |
| `next` weekday | `by next Tuesday` |
| Relative day | `by tomorrow`, `by EOD`, `by EOD tomorrow`, `by tomorrow` |
| Relative period | `by end of next week`, `by end of month`, `by mid-October` |
| Sentence-embedded after em-dash | `Sam to cut cloud costs by 10% — proposal by 2026-10-09` |
| Table cell | `\| 2026-10-09 \|` |
| None | `Rahul to estimate the SSO work`, `Sam to write… ` (many) |

### 6b. Things that look like dates but aren't due dates
- `Karan to freeze invoice edits from 9 Oct` – **start** date ("from"), not a deadline.
- `Sam to schedule cutover for Saturday 10 Oct` – the *event* date, not when the scheduling must happen.
- `Meera to demo the portal to Acme on 2026-10-14` – event date.
- `Karan to export last quarter invoices by 10 Sep` ✓ real due date (but the nearby `Priya to draft the test plan … by end of next week` is only relative).
- `10%` in `cut cloud costs by 10%` contains "by 10" — a naive `by <number>` regex would read **"by 10"** as a day-of-month.
- `Priya to write acceptance tests … by 18 Sep` fine, but `Lena to collect 5 customer quotes` contains "5" which isn't a date either.

### 6c. Ambiguities in relative dates
- "by Friday" in a meeting held *on* Friday — ambiguous (today vs next week). Meeting weekday matters: e.g. `2026-09-18` (Fri) `@anita … by Mon`, `2026-10-02` (Fri) `Meera … by Wednesday` – ok. A meeting on Thursday with "by Thursday" (e.g. `2026-09-22` Tuesday "Thursday" fine; `2026-09-10` Thursday "by tomorrow" = Fri 11th).
- "by end of next week" (`2026-09-03`, a Thursday) → Fri 11 Sep or Fri 18 Sep?
- "by mid-October" → no single date.
- "by next Tuesday" in `2026-10-05` (Monday): next calendar Tuesday = 6th or 13th?
- "by EOD tomorrow" (`2026-09-21`, Monday) → Tue 22 Sep EOD.
- "by Oct 3rd" is a **Saturday** (2026-10-03).
- **No year** in many day-month forms (`by 10 Sep`, `by 7 Oct`) – inferred from the meeting date.
- Dates that **cross a year boundary** are not present in the data.
- A due date earlier than the meeting date does not occur, *but* stale open items do (see §7).

### 6d. Relative dates resolved against the wrong day
`2026-10-03-sales-pipeline.md` (`Date: sometime last week`) has `Meera to chase Orbit Labs by Friday` – even using the filename date (a Saturday) it's unclear which Friday.

---

## 7. Duplicate / repeated tasks

The same task is restated across meetings, often **reworded**, with changing due dates, and closed by an `[x]` in a later meeting. Exact text matching will miss nearly all of them; fuzzy matching on (owner, verb+object) is needed.

### 7a. Same task, reworded, tracked across meetings (open → … → done)
| Task | Occurrences | Notes |
|---|---|---|
| **Priya N. sends revised quote to Acme** | `09-01` "Priya to send the revised quote to Acme by Friday" → `09-08` "Priya N. to send revised quote to Acme — by Friday" → `09-15` `[x]` "Priya to send the revised quote to Acme" | The same Friday due date is repeated; owner spelled three ways; 09-08 is **open** after 09-01 already open. |
| **Rahul (Mehta) sets up staging** | `09-01` "…by 2026-09-08" → `09-08` `[x]` "Rahul to set up the staging environment" | closed without due date. |
| **Anita shares wireframes** | `09-01` "by Thursday" → `09-15` "Anita to share updated wireframes by Thursday" → `09-22` "…by Thursday" | **Never closed** (slip: *"Wireframes slipped a week"*). Three occurrences, "Thursday" each time. |
| **Sam confirms cloud budget** | `09-01` (no due) → `09-15` "by Friday" → `09-22` `[x]` | |
| **Rahul fixes pagination** | `09-15` "Rahul to fix the pagination bug" → `09-22` "…by Wednesday" → (`09-25` "fix the top three critical bugs by 2026-10-02" overlaps) | not explicitly closed. |
| **Karan exports last-quarter invoices** | `09-03` "by 10 Sep" → `09-17` `[x]` | |
| **Rahul (Verma) reviews schema mapping doc** | `09-03` "by Monday" → `09-17` "Rahul to review the schema mapping doc" | still open; "Schema review is still outstanding". |
| **Anita finalises welcome-email copy** | `09-14` "by Wed 16 Sep" → `09-24` "by Friday" → `10-05` `[x]` | |
| **Priya (Shah) writes signup acceptance tests** | `09-14` "by 18 Sep" → `09-24` `[x]` | |
| **Rahul estimates SSO** | `09-14` (no due) → `09-24` "by Monday" → `10-05` morphs into "start SSO spike by next Tuesday" | related but different task. |
| **Lena collects 5 customer quotes** | `09-14` "by end of month" → `09-24` "by 2 Oct" → `10-05` "publish the customer quotes by 9 Oct" | due date drifts; last one is *publish*, a follow-on. |
| **Meera books Acme CTO call** | `09-10` (no due) → `09-28` "by Wednesday" → `10-14` `[x]` | |
| **Priya (Nair) prepares renewal one-pager** | `09-28` "by Friday" → `10-14` "Priya to prepare the renewal one-pager" | still open. |
| **Karan freezes invoice edits from 9 Oct** | `09-29` "from 9 Oct" → `10-08` "from 9 Oct" | **verbatim duplicate**, both open. |
| **Priya N. notifies customers about maintenance window** | `09-29` "by 2026-10-05" → `10-08` `[x]` | |
| **Rahul deploys beta to staging** | `10-01` "by Friday" → `10-06` "by tomorrow" → `10-13` `[x]` | |
| **Karan approves Q4 cloud spend** | `09-30-standup` "by 2026-10-02" → `10-02` `[X]` | |
| **Meera sends Acme procurement form / asks for procurement contact** | `09-08` "ask Acme for their procurement contact" → `09-22` "send Acme the procurement form by 2026-09-25" → `10-01` `[x]` | two related tasks. |
| **Meera updates pipeline sheet / shares Q4 pipeline forecast** | `09-16` "update the pipeline sheet by Friday" → `10-02` "share the Q4 pipeline forecast by Wednesday" | related, not identical. |
| **Lena updates CRM / Acme notes** | `09-10` "Someone to update the CRM notes" (unowned) → `10-10` `[x]` "Lena to update the Acme account notes" | the unowned item may or may not be this. |
| **Priya (Shah) invoice-rounding work** | `09-03` "draft the test plan for invoice rounding by end of next week" → `09-29` "Priya S. to run the invoice rounding tests by Thursday" | continuation. |
| **Karan: refund affected customers** | `09-21` appears **twice** in one file (once in a quoted block — not real — and once in the real list) | see §8. |
| **Meera demo to Acme** | `10-06` "demo the portal to Acme on 2026-10-14" → `10-13` "Meera to follow up on the demo" | different tasks. |

### 7b. Duplicate/near-duplicate *within one file*
- `2026-09-30-q4-offsite.md`: no true duplicates; `Priya to own the hiring plan…` is the checkbox form of the prose "someone has to own the plan".
- `2026-09-21-incident-review.md`: `- [ ] Karan to refund affected customers by Friday` (in a blockquote) vs `- [ ] Karan to refund affected customers` (real).
- `2026-09-18-design-review.md`: `Anita & Rahul to agree on the component API` vs `@anita: audit colour contrast` – different, but Anita appears in two forms (`@anita` handle and "Anita").

### 7c. Duplicate-detection challenges
- Same text, **different person** (same first name): `Priya to…` across streams (see §4). Must key on owner identity.
- Same task, **different wording**: *"send the revised quote"* vs *"send revised quote"*; *"update the pipeline sheet"* vs *"share the Q4 pipeline forecast"*.
- Same task, **different due date**: date drift is a signal (slip), not a reason to treat items as different.
- **Completion appears as a new line** (`[x]`) in a later meeting rather than editing the earlier line. Earlier open item stays "open" forever unless matched to the `[x]` item.
- Completed items often have **no due date** while earlier open ones do.
- Items that are **checked on first appearance** (e.g. `09-17` `[x] Karan to export last quarter invoices`, `10-14` `[x] Meera to book the renewal call`) – no earlier-open twin found in-file for some; the earlier open item lives in a different meeting.
- Items that are **never closed**: Anita's wireframes (3×), Rahul's pagination fix (2×), Karan's freeze (2×), Priya's one-pager (2×), Rahul's schema review (2×).

---

## 8. "Traps": text that looks like actions but isn't

| File | Trap | Why it's not real |
|---|---|---|
| `2026-09-21-incident-review.md` | `> - [ ] Karan to refund affected customers by Friday` (inside a `>` blockquote) | The note itself says: *"The quoted line above is customer success's wish, not an agreed action. The real actions are below."* The real one (no due date) is in `## Action items`. |
| `2026-10-09-security-review.md` | A fenced code block containing `- [ ] Owner to remediate finding by <date>` | Auditor's template; *"lines below look like tasks but are not ours"*. Owner "Owner" is not a person; `<date>` is a placeholder. |
| `2026-10-09-security-review.md` | HTML comment `<!-- - [ ] Sam to buy hardware tokens for everyone by Friday  (cut from the agenda, not agreed) -->` | Commented out; explicitly "not agreed". |
| `2026-09-19-offsite-draft.txt` | `- [ ] Book the venue` | Draft agenda; "Not a meeting note"; wrong extension. |
| `scratch.md` | `# Meeting` / `Date:` text in a binary blob | Corrupt file. |
| `2026-09-18-design-review.md` (prose) | *"Everybody should look at the prototype before next time."*; *"Nobody has written the design-system changelog since August."*; *"they will settle it between them"* | Commitments in prose, no checkbox. Overlaps with real items `Everyone to review the prototype…` and `TBD to write the design-system changelog`. |
| `2026-09-30-q4-offsite.md` (prose) | *"no decision, but someone has to own the plan"* (QA hire vs contract) | An implicit action with no checkbox. Parking lot (`Office move, the Friday demo slot…`) is explicitly "Nothing agreed". |
| `2026-10-07-standup.md` | "Rahul … Anita's PR" | owner confusion (see §5c). |
| `2026-09-02-standup.md` etc. | `Discussion` text like "Rahul is blocked on repo access" | status statements, not tasks. |

Parser implications: ignore checkboxes inside blockquotes, fenced code, and HTML comments; but **do** pick up non-checkbox formats (table, `ACTION:`) and nested items.

---

## 9. Other structural variants worth noting

| Variant | Example | Impact |
|---|---|---|
| Header is `# Meeting: <title>` | `# Meeting: Quote portal kickoff` | colon + title; title sometimes contains a colon itself: `# Meeting: Incident review: billing double-charge` → don't split on every `:`. |
| Title with parenthetical | `# Meeting: Design review (brain dump)` | |
| YAML front matter instead of header | `---\ntitle: Team standup\ndate: 2026-09-16\nattendees: [..]\n---` | different keys/case (`date:` vs `Date:`); no `# Meeting:` line. |
| Section headings | `## Discussion`, `## Action items`; offsite has `## Morning: where we are`, `## Afternoon: people and process`, `## Parking lot` | heading name varies; offsite lacks the action heading. |
| Discussion text containing actions | `Meera will help get a procurement contact at Acme` (prose ≈ later `Meera to ask Acme…` action) | prose-to-action inference is out of scope but explains why items appear. |
| Cross-references | `Rahul to review Anita's PR` | |
| Multiple meetings per topic | `quote-portal-weekly` ×6, `billing-*` ×5, `acme-renewal-*` ×3, `onboarding-*` ×3, `standup` ×6 | repeated recurring series. |

---

## 10. Summary of key facts for design

1. **Date parsing** needs ≥5 formats + filename fallback + "unknown" state.
2. **Owner identity** = first name + attendee context; 2 collision pairs; 6 genuinely ambiguous lines; `Priya N.`/`Priya S.` initials exist.
3. **Owners can be**: person, group (`Everyone`, `Team`), unowned (`Someone`, `TBD`), multiple (`Anita & Rahul`), `@handle`, or table cell.
4. **Action syntax**: three bullet markers × three states (`[ ]`, `[x]`, `[X]`), nesting, table rows, `ACTION:` prefix, no-heading file.
5. **Due dates**: ISO, `10 Sep`, `Oct 3rd`, `15 October`, `Wed 16 Sep`, weekday names, `tomorrow`, `EOD`, `end of next week`, `mid-October`, `next Tuesday`; none in many items; `from`/`on` dates aren't deadlines; `10%` can fool a regex.
6. **Duplicates** are pervasive and reworded; completion is a new `[x]` line in a later file; some verbatim repeats; some tasks never close.
7. **Non-actions to skip**: blockquote, fenced code, HTML comment, `.txt` draft, binary file, prose.
8. **Malformed files**: 1 empty, 1 binary, 1 headerless, 1 bad date, 1 no attendees, 1 wrong extension/non-note, plus 1 CRLF and 2 front-matter files that a strict parser would also reject.

## 11. Open questions for you (decisions I'd rather not guess)

1. Ambiguous owner (`Priya`, `Rahul` with both present): flag as *ambiguous*, or apply a heuristic (e.g. last explicit initial `Priya N.` implies bare `Priya` ≠ N.)?
2. Should `untitled.md`, `.txt`, empty and binary files be **reported as skipped/errors** or silently ignored?
3. Should group/unowned items (`Everyone`, `TBD`, `Someone`, `Team`) appear as unassigned action items?
4. Relative due dates ("by Friday" said on a Friday; "next Tuesday"; "end of next week"): which resolution rule do you want, and should unparseable dates (`mid-October`) stay as raw text?
5. Duplicate policy: merge the open→done chain into one task with history, or keep every row and just link them?
6. Prose commitments with no checkbox (e.g. "someone has to own the plan"): out of scope?
