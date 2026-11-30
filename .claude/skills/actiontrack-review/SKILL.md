---
name: actiontrack-review
description: ActionTrack spec-conformance code review of a diff or files - checks behaviour against specs/*.md, the never-send/never-delete/never-guess rules, error handling, and test coverage of acceptance criteria. Use before committing or when asked to review changes in this project.
---

# actiontrack-review

Review the changed code against the specs, not against taste. Read the governing spec files for the touched area first (map in CLAUDE.md). Layering/module-boundary questions go to `architecture-review`; don't duplicate them here.

## Review in this order
1. **Spec conformance**: for each behaviour changed, find its `FR-*`/`AC-*`. Report deviations (wrong exit code, message text, sort order, filter semantics, date rule) and behaviour with no spec backing (scope creep or spec gap).
2. **Hard rules**: Gmail send path or send-tool names outside the `gmail.py` deny-list · any deletion of `action_items` other than FR-DB-8 · guessed owner/date (silent resolution of ambiguity, inferred year/weekday outside `04`) · writes into `notes/` or to note files · real clock used in pure code.
3. **Correctness hot spots** (where this project breaks):
   - weekday/week arithmetic, year inference around Dec/Jan, same-weekday "+7"
   - regex catching `by 10%`, `from`/`on` dates, `Anita's` as owner
   - masking not preserving line numbers; table end detection
   - owner resolution order-dependence; multiple owners dropping one
   - duplicate linking across different people, threshold boundaries (0.70), superseded rows leaking into `list`/`followup`
   - re-ingest: item IDs stable, CLI-done preserved, vanished lines deleted
   - SQL string-building instead of parameters
4. **Errors**: a bad file/skip never aborts ingest; exit codes 0/1/2 and message prefixes match `specs/06`; Gmail failure prints the draft and exits 1 (`--all` continues).
5. **Tests**: each changed behaviour has a test named after its AC; fakes used for Gmail; `--db`/`--today` always passed; no weakened assertions.

## Output
Findings ordered by severity: `[blocker|major|minor] file:line – what's wrong – spec ID – suggested fix`. Then one line each for "spec gaps found" and "ACs not yet tested". No praise padding; if nothing found, say what was checked. Don't edit code unless asked; don't edit specs at all.
