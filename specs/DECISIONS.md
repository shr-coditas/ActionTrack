# Decisions Log

## Resolved by you
| # | Decision | Where reflected |
|---|---|---|
| D1 | `followup` invokes `claude -p` with **only** the Gmail create-draft tool allowed (send tools explicitly denied) | `07` |
| D2 | Recipient via `--to` flag (single-owner mode); no recipient otherwise | `01` §4, `07` |
| D3 | Support both `followup <owner>` and `followup --all` | `01` §4, `07` |
| D5 | Ambiguous owner: task saved, assigned to nobody until clarified; `actiontrack assign <task-id> <owner>` is a future, out-of-scope command | `02` item_owners, `04` |
| D6 | Support all identifiable formats: `ACTION:` lines and Owner/Action/Due tables are extracted (fixture now 119 items) | `03` |
| D7 | Keep undated/headerless files; extract what is confident; leave uncertain dates empty; print the WARNING block | `03`, `04`, `06` |
| D8 | Link only on high-confidence match; low-confidence stays separate; never delete, keep references | `05` |
| D10 | Store **all** owners on an item; each owner sees it in their follow-up | `02`, `04`, `07` |
| D4, D9, D11 | You didn't object, so the defaults stand: overdue = not done and due < today, `open` excludes overdue, `--due-before` strict; relative-date rules; Python 3.11 + `argparse` + `sqlite3` | `01`, `04`, `02` |

## How I made your answers concrete (please check these)

### Q1. "High confidence" = same owner set + Jaccard ≥ 0.70 + ≥ 2 content words
I raised the threshold from 0.5 to 0.70 so only near-identical wording links (your rule 2). Effect on the fixture: `09-01` "share *first* wireframes" now stays a **separate open item** next to the linked `09-15`/`09-22` pair, and Priya Shah's "draft the test plan" ≠ "run the rounding tests". Tell me if you'd rather accept more links (0.5–0.6).

### Q2. Due dates are **not** inherited across duplicates
Earlier spec carried a previous due date forward when the latest restatement had none. Under "leave uncertain dates empty", I dropped that. Consequence: Rahul Verma's `09-17` "review the schema mapping doc" has no due date, so it can't show as overdue (the `09-03` row with 2026-09-07 stays visible via `--show-duplicates`). Alternative: keep inheritance, marked.

### Q3. Filename date is still used as a fallback
`2026-10-03-sales-pipeline.md` says `Date: sometime last week` but its filename is `2026-10-03`. I treat the filename date as confident (it's an explicit date) and warn. If you consider it "uncertain", that file's relative dates ("by Friday") would be left empty instead.

### Q4. Your sample warning vs. the real `untitled.md`
Your example says "Extracted 3 action items / 1 valid due date / 2 unknown". The actual file has **2** items, and with no meeting date "by Friday" can't be resolved, so the real output is 2 items, **0** valid, 2 unknown. The *format* is implemented as you wrote it; the numbers come from the data. (Did you intend a different/updated `untitled.md`?)

### Q5. Owner words that match nobody on the roster
New kind `unknown` (name kept, not assigned). Distinct from `unassigned` (`Someone`, `TBD`). When the roster later learns that person, the next ingest resolves it automatically (ingest order never matters).

### Q6. `claude -p` details to settle at implementation
Exact flags (disabling built-in tools), how the draft id is returned, and the connector's tool name (`mcp__claude_ai_Gmail__create_draft`, overridable) will be verified against the installed `claude --help`. Draft text is sent to your Claude account as part of the prompt.

## Resolved during implementation
| # | Decision | Where reflected |
|---|---|---|
| I1 | A recognised date expression at the very **end** of a task counts as due even without `by`/`due` (FR-DUE-1b), except after `from/on/for/until/till/since/at/in/of/after/before/than/to`. Gives the offsite `ACTION: Karan to circulate the offsite summary tomorrow` due 2026-10-01 (AC-DUE-20, AC-PAR-2 stand). Supersedes an earlier answer (strict `by`/`due` only). | `03`, `04` |
