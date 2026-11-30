---
name: spec-writer
description: Write or change ActionTrack specifications in specs/. Use when a feature, behaviour, edge case, or decision isn't covered by an existing FR/AC, when a spec needs amending, or before implementing anything the specs don't define.
---

# spec-writer

Specs in `specs/` are the source of truth (CLAUDE.md). This skill keeps them consistent when they change.

## Process
1. **Locate**: grep `specs/` for the area (FR/AC IDs, keywords). Read the whole governing file plus `specs/DECISIONS.md` and the MVP scope/out-of-scope lists in `specs/README.md`.
2. **Gap or change?** If existing text already covers it, don't write anything. If it's out of scope per README, say so and stop.
3. **Draft the change** and show it to the user *before* writing files. Lead with anything that needs their decision, each with a recommended default.
4. **Apply** only after approval, then update every place the change touches (checklist below).

## Format (match the existing files)
- Requirement: `FR-<AREA>-<n>` one testable sentence. Acceptance: `AC-<AREA>-<n>` in Given/When/Then or an input→expected table.
- Every feature has: expected behaviour, edge cases, acceptance criteria.
- Acceptance criteria cite **real fixture files and exact values** from `notes/` (e.g. "`2026-09-03` … by end of next week ⇒ 2026-09-11"), plus a synthetic case when the fixture lacks one. Verify values against the files (weekday arithmetic!) rather than guessing.
- Open choices get a `D#` entry in `DECISIONS.md` with options and a recommendation; mark them `[DECISION D#]` in the spec until resolved.
- Keep it MVP: no speculative options, flags, or formats. Prefer deleting scope to adding it.

## Consistency checklist (cross-file)
- Fixture counts in `README.md` (files ingested/skipped, item count, ambiguous count, people) still true?
- Exit codes and message text: `06-error-handling.md` ↔ command specs `01`/`07`.
- Schema columns: `02` ↔ any spec mentioning fields; `08-architecture.md` module table if responsibilities move.
- Resolved decision recorded in `DECISIONS.md` table with where it's reflected.
- Existing ACs contradicted by the change are rewritten, not left stale.

## Don't
- Don't describe implementation (functions, libraries) in behavioural specs; that belongs in `08-architecture.md`.
- Don't restate other specs; link by ID (`see 04 §B2`).
- Don't edit specs to match code. If code and spec disagree, ask which is right.
