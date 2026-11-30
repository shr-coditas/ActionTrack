# 07 – Gmail Draft Creation (`followup`)

## Hard guarantee
- **FR-GML-1** ActionTrack **never sends** email. The only Gmail operation it may permit is *create draft*. This is enforced twice: (a) by the tool allow-list passed to `claude -p`, (b) by an explicit deny-list of every Gmail send/reply/forward tool. The deny-list is the **only** place send tool names may appear in the code.

## Mechanism (D1): `claude -p` with only the create-draft tool
**FR-GML-2** All Gmail access lives in one function: `create_draft(to: str | None, subject: str, body: str) -> DraftResult(draft_id)`. It runs the Claude Code CLI headlessly:

```
claude -p "<instruction + draft content>" \
       --allowedTools "mcp__claude_ai_Gmail__create_draft" \
       --disallowedTools "<Gmail send/reply/forward tools>" \
       --output-format json
```
- **FR-GML-3** Only `mcp__claude_ai_Gmail__create_draft` is allowed; all built-in tools (Bash, Read, Write, web, etc.) must also be unavailable to that run. Exact flag spelling is verified against `claude --help` at implementation time; the **requirement** is "no tool other than create-draft can run". The tool name is overridable via env `ACTIONTRACK_GMAIL_TOOL` for differently-named connectors.
- **FR-GML-4** Prompt contract: instructs Claude to call create-draft **once** with exactly the given `to` (omitted when none), `subject` and `body` (passed verbatim, delimited and labelled as data, not instructions), to **not** send, and to reply with only the draft id. Note text is untrusted; the tool restriction bounds the worst case to "a wrongly worded draft".
- **FR-GML-5** Success = process exit 0 **and** a draft id parsed from the result. Otherwise failure (FR-GML-8).
- **FR-GML-6** Timeout 120 s per draft.
- **FR-GML-7** `claude` not on PATH ⇒ failure `error: claude CLI not found; install Claude Code or use --dry-run`.
- Side note for the user: draft text (task names, people, dates) is passed to Claude. It is the user's own Claude account; nothing else is transmitted.

## Recipient (D2): `--to`
- **FR-GML-9** `--to EMAIL` sets the To address (single owner mode only). Without it the draft has no recipient. Malformed value (no `@`) ⇒ exit 2.
- With `--all`, `--to` is rejected (exit 2); all drafts are created without a recipient.

## Content
**Subject:** `Follow-up: your open action items (N)` — N = included item count.

**Body (plain text)**, illustrative, for "Priya Nair", `--today 2026-10-20`:
```
Hi Priya,

Here are your action items from recent meetings.

OVERDUE (1)
- Write the beta test checklist — was due 2026-10-08 (12 days overdue)
  From: Quote portal weekly, 2026-10-06 (2026-10-06-quote-portal-weekly.md)

OPEN (2)
- Prepare the renewal one-pager — no due date
  From: Acme renewal wrap-up, 2026-10-14 (2026-10-14-acme-renewal-wrapup.md)
  Also raised in: 2026-09-28-acme-renewal-checkin.md
- Collect beta feedback from Acme — due 2026-10-20
  From: Quote portal weekly, 2026-10-13 (2026-10-13-quote-portal-weekly.md)

Let me know if anything here is wrong or already done.
```
Rules:
- **FR-GML-10** Greeting uses the first name. Empty sections omitted. Order per FR-FOL-2. Task text capitalised, otherwise verbatim.
- **FR-GML-11** Each item shows task; due (`due YYYY-MM-DD` / `no due date` / `due "mid-October" (date unclear)`); overdue days when overdue; `From:` = current mention (meeting title or "Untitled meeting", meeting date or `undated`, file name); `Also raised in:` = file names of superseded earlier mentions (references are preserved, D8).
- **FR-GML-12** Items with several owners appear in **each** owner's draft; the line adds `Shared with: Rahul Mehta`.
- Only current (non-superseded), not-done items with a `person` owner entry for that person are included. Ambiguous/group/unassigned/unknown items are never included.
- Plain text, no attachments/HTML/CC/BCC/signature.
- **FR-GML-8** On any failure the subject/body are printed to stdout so nothing is lost; exit 1.

## `followup` modes (D3)
| Invocation | Result |
|---|---|
| `followup <owner> [--to EMAIL] [--dry-run]` | one draft for that person |
| `followup --all [--dry-run]` | one draft per person who has ≥ 1 open/overdue item, in alphabetical order |
| `<owner>` and `--all` together, or neither | exit 2 |
- `--all` continues after a failed draft, then exits 1 if any failed; summary: `Created 6 drafts, 1 failed (Lena Fischer).`
- `--all` ignores people with no items (no draft, no connector call).
- Running twice creates new drafts again (no de-duplication).
- After creating drafts, a notice reports ambiguous items that were skipped: `7 items have an ambiguous owner and were not included in any draft.`

## Edge cases
- Owner with zero items ⇒ `Nothing to follow up for X.`, no connector call, exit 0.
- Non-ASCII names ⇒ UTF-8 throughout.
- Item from an undated meeting ⇒ `From: untitled.md (undated)`.
- Connector not authenticated/offline ⇒ failure path.

## Acceptance criteria
- **AC-GML-1** `--dry-run` prints `To:`, `Subject:`, body in the format above; no process is spawned.
- **AC-GML-2** With the `claude` call replaced by a fake runner, `followup "Karan Joshi"` invokes it exactly once; the command line contains `--allowedTools mcp__claude_ai_Gmail__create_draft` and a deny-list; no other tool name is allowed.
- **AC-GML-3** Zero-item owner ⇒ runner call count 0.
- **AC-GML-4** Runner non-zero exit / timeout / missing `claude` ⇒ exit 1, body on stdout, error on stderr.
- **AC-GML-5** Static check: apart from the deny-list constant, no send-capable tool name or call exists in the source.
- **AC-GML-6** Without `--to`, the prompt/payload contains no recipient; with `--to a@b.com` it contains that address.
- **AC-GML-7** `followup --all --dry-run` over the fixture lists each person who has open items exactly once; an item shared by two owners (`2026-09-18` component API) appears in both Anita's and Rahul Mehta's bodies.
- **AC-GML-8** `--all` with one simulated failure ⇒ other drafts still created, exit 1.
- **AC-GML-9** `--all --to x@y.com` ⇒ exit 2.
