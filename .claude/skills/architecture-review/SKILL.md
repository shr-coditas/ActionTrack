---
name: architecture-review
description: Review ActionTrack code or a proposed design against specs/08-architecture.md - layering, dependency direction, module boundaries, MVP scope creep. Use when adding modules/dependencies, moving logic between modules, or before finishing a feature that touches several modules.
---

# architecture-review

Read `specs/08-architecture.md` first; it defines the modules and rules. Review what exists (Grep imports, read the changed modules); report only violations and risks.

## Checks
1. **Layering**
   - Pure modules (`dates`, `parsing`, `owners`, `duplicates`, `queries`, `followup`, `models`, `errors`) must not import `sqlite3`, `subprocess`, `os`-level I/O (besides what `parsing` receives as bytes), `repository`, `db`, `gmail`, `cli`; and must not call `date.today()`/`datetime.now()`.
   - SQL only in `db.py`/`repository.py`, always parameterised.
   - `cli.py` has no business logic: parse args → call → print/exit code.
   - `gmail.py` is the only module using `subprocess` and the only one naming Gmail tools.
2. **Derive, don't mutate**: owner entries and duplicate links are recomputed from stored facts after ingest; nothing else writes them. Ingest result must be independent of file order (AC-DUP-11, AC-DB-7).
3. **Spec traceability**: each new public function maps to an FR/AC; behaviour with no spec ⇒ flag as a spec gap (route to `spec-writer`), not as acceptable.
4. **MVP discipline**: flag new dependencies, new commands/flags, new modules not in `08`, config files, abstractions with a single implementation (except the injectable `runner`), caches, async, plugin systems.
5. **Failure containment**: one bad file must not abort ingest; one transaction per file; Gmail failures return the draft text instead of losing it.
6. **Non-negotiables** (CLAUDE.md): never-send, never-delete, never-guess, `notes/` untouched.

## Output
A short list: `[blocker|should-fix|note] module:line – problem – which rule/spec ID – smallest fix`. If clean, say "No architecture issues" and list what you checked. Don't rewrite code; don't restate the rules.
