# 05 – Duplicate Detection

## Why
Notes restate the same task in later meetings, reworded, with shifting due dates, and close it with a fresh `[x]` line instead of editing the old one (`notes-analysis.md` §7). Without linking, `list` shows the same task repeatedly and an earlier open line stays open after a later `[x]`.

## Three rules (D8)
1. **High-confidence match ⇒ link** as the same task.
2. **Low-confidence match ⇒ keep separate.** When unsure, don't link. (A missed link costs one extra row; a wrong link hides a real task.)
3. **Never delete.** Every item keeps its own row and its reference back to the note (`source_file`, `line_no`, `raw_text`). Linking only sets `group_id` / `superseded_by`.

## What "high confidence" means
Items A and B are linked iff **all** hold:
1. **Same owner set** (D10): the sets of owner entries are equal, where an entry's key is `person:<id>` or `ambiguous:<first name>:<sorted candidate ids>`. Items with any `group`, `unassigned` or `unknown` entry are never linked. (Priya Nair's and Priya Shah's tasks therefore never link.)
2. **Task similarity ≥ 0.70 (Jaccard)** between *content-token sets*:
   lowercase → split on non-alphanumerics → drop tokens of length < 2 and pure digits → drop stopwords (`the a an to of for on in at with and by from this that`) → strip a trailing `s` on tokens longer than 3 characters. (Due phrases and owner prefix are already removed from `task`.)
3. **At least 2 content tokens** in each task.
4. Linking is transitive (union-find).

Anything scoring below 0.70 is rule 2: separate tasks. No "maybe duplicate" hints in the MVP.

## Group processing (recomputed fully after every ingest)
- Order members by `(meeting_date, file_name, line_no)`; undated meetings sort **before** dated ones.
- `group_id` = id of the earliest member; singletons have `group_id = NULL`.
- **Current item** = latest member; every other member gets `superseded_by = current.id`.
- **Effective status** = the current item's status (a later `[x]` closes the earlier open mentions; a later open restatement reopens).
- **Due date** = the current item's own due date. **No inheritance** from earlier mentions (a missing date stays empty, consistent with D7); earlier due dates stay visible on the earlier rows.
- Superseded rows: hidden in `list` by default (`--show-duplicates` shows them, each with its own source), excluded from `followup` counts, but referenced there ("Also raised in…", `07`).
- `done <superseded id>` ⇒ marks the current item done (FR-DON-2).

## Edge cases
| Case | Behavior |
|---|---|
| Same task restated with a different due date | linked; current mention's date shown |
| Reworded but overlapping 0.5–0.69 (e.g. `09-01` "share first wireframes" vs `09-15` "share updated wireframes" = 2/4) | **not linked** (rule 2). `09-15` and `09-22` (identical) still link to each other |
| Plan vs execute (`09-03` "draft the test plan for invoice rounding" vs `09-29` "run the invoice rounding tests" = 3/6) | not linked |
| Follow-on tasks (`collect customer quotes` → `publish the customer quotes`) | not linked |
| Same wording, different Priya / Rahul | not linked (owner sets differ) |
| Same wording, same owner, two ambiguous `Priya` entries with identical candidates | linked |
| Exact duplicate in the same file | linked; later line is current |
| Identical wording but one is undated meeting | linked; undated is treated as earliest, never "current" over a dated one |
| `[x]` with no open twin | stands alone |
| Tasks with < 2 content tokens | never linked |

## Acceptance criteria (fixture)
- **AC-DUP-1** Priya Nair "send revised quote to Acme" (`09-01`, `09-08`, `09-15`): one group; current = `09-15`, done; the other two superseded and still present in the DB with their original file and line.
- **AC-DUP-2** Anita Desai wireframes: `09-15` and `09-22` linked (current `09-22`, open, due 2026-09-24); `09-01` ("first wireframes") **not** linked and remains a separate open item.
- **AC-DUP-3** Karan "freeze invoice edits from 9 Oct" (`09-29`, `10-08`): one group, current `10-08`.
- **AC-DUP-4** Meera "book the renewal call with Acme's CTO" (`09-10`, `09-28`, `10-14`): one group, current `10-14`, done.
- **AC-DUP-5** Rahul Mehta "deploy the beta to staging" (`10-01`, `10-06`, `10-13`): one group, current done.
- **AC-DUP-6** Rahul Verma "review the schema mapping doc" (`09-03` due 2026-09-07, `09-17` no due): linked; current `09-17` open with **no** due date; `--show-duplicates` still shows the `09-03` row with 2026-09-07.
- **AC-DUP-7** Priya Shah `09-03` test-plan task and `09-29` rounding-tests task are **not** linked.
- **AC-DUP-8** `2026-09-17` ambiguous "Priya to sign off the cutover checklist" links to nothing.
- **AC-DUP-9** Lena "collect 5 customer quotes…" `09-14` ↔ `09-24` linked; `10-05` "publish the customer quotes" not linked.
- **AC-DUP-10** `COUNT(*)` of `action_items` is identical before and after the linking step (nothing deleted); every row keeps non-null `source_file`/`line_no`/`raw_text`.
- **AC-DUP-11** Result is independent of file ingestion order.
- **AC-DUP-12** `list` footer reports `(+N earlier mentions hidden)`; `--show-duplicates` row count = total rows.
