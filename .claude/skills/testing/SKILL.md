---
name: testing
description: Write and run ActionTrack tests with pytest, derived from the specs' acceptance criteria. Use before implementing a feature (tests first), when adding tests, when a test fails, or to check spec coverage.
---

# testing

## Principle
Tests encode the `AC-*` criteria in `specs/`. Start from the spec's ACs for the feature, not from the code.

## Layers (see `specs/08-architecture.md` §9)
| Layer | Files | Rules |
|---|---|---|
| Pure unit | `test_dates`, `test_parsing`, `test_owners`, `test_duplicates` | Table-driven (`pytest.mark.parametrize`); no DB, files or clock; pass meeting date/`today` explicitly |
| Integration | `test_ingest`, `test_list_done`, `test_followup`, `test_gmail` | `tmp_path` DB and synthetic notes from `tests/fixtures/`; fake `runner` for Gmail |
| Acceptance | `test_acceptance_fixture` | Runs the real `notes/` through `ingest`; asserts README fixture facts and cited ACs. Read-only on `notes/` |

## Conventions
- Name tests after the spec ID: `test_ac_due_3_monday_after_thursday_meeting`. Put FR IDs in docstrings when no AC exists.
- Expected values come from the spec tables; if a spec value looks wrong, **stop and raise it** — don't adjust the test to pass.
- Every CLI test passes `--db <tmp>` and `--today <fixed date>`. Never use the real clock or a repo-level DB.
- **Never** spawn `claude` or touch Gmail: inject a fake runner that records argv/stdin and returns canned output (success, non-zero exit, timeout, missing binary).
- Exit codes and message prefixes (`error:`/`warn:`/`skip:`) are asserted for each row of `specs/06`.
- Order-independence: ingest the same notes in two different orders and compare DB state (AC-DUP-11, AC-DB-7).
- Never-send guard: a test greps `src/` and asserts send-tool names occur only in `gmail.py`'s deny-list (AC-GML-5). Never-delete guard: item row count unchanged by duplicate linking (AC-DUP-10).
- Add a failing regression test first for every bug.
- Keep tests fast (<5 s total) and independent; no shared mutable state.

## Running
```
pytest                  # everything
pytest tests/test_dates.py -k ac_due
pytest -x -q            # stop at first failure
```
When reporting results, state counts (passed/failed/skipped) and which ACs are covered vs. still untested. A skipped or xfailed test needs a reason pointing to a spec ID or decision.
