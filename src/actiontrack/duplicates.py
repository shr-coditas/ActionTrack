"""Duplicate detection (specs/05). Pure.

Links only high-confidence matches (same owner set, Jaccard >= 0.70, >= 2 content tokens).
Nothing is deleted; the result only says which rows form a group and which one is current.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

THRESHOLD = 0.70
MIN_TOKENS = 2
STOPWORDS = frozenset("the a an to of for on in at with and by from this that".split())


@dataclass
class DupItem:
    id: int
    meeting_date: str | None  # ISO or None (undated sorts first)
    file_name: str
    line_no: int
    task: str
    owner_entries: list[tuple]  # (kind, person_id, owner_raw, candidate_ids)


def content_tokens(task: str) -> frozenset[str]:
    out = set()
    for tok in re.findall(r"[a-z0-9]+", task.lower()):
        if len(tok) < 2 or tok.isdigit() or tok in STOPWORDS:
            continue
        if len(tok) > 3 and tok.endswith("s"):
            tok = tok[:-1]
        out.add(tok)
    return frozenset(out)


def jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    return len(a & b) / len(a | b) if (a or b) else 0.0


def owner_key(entries: list[tuple]) -> frozenset | None:
    """Same owner set; None when any owner is group/unassigned/unknown (never linked)."""
    key = set()
    for kind, person_id, raw, cands in entries:
        if kind == "person":
            key.add(("p", person_id))
        elif kind == "ambiguous":
            first = (raw or "").strip().lstrip("@").split()[0].lower() if raw else ""
            key.add(("a", first, tuple(sorted(cands))))
        else:
            return None
    return frozenset(key) if key else None


def _order(it: DupItem) -> tuple:
    return (it.meeting_date is not None, it.meeting_date or "", it.file_name, it.line_no, it.id)


def link(items: list[DupItem]) -> dict[int, tuple[int | None, int | None]]:
    """Return {item_id: (group_id, superseded_by)} for every item."""
    result: dict[int, tuple[int | None, int | None]] = {it.id: (None, None) for it in items}
    tokens = {it.id: content_tokens(it.task) for it in items}
    buckets: dict[frozenset, list[DupItem]] = {}
    for it in items:
        key = owner_key(it.owner_entries)
        if key is not None and len(tokens[it.id]) >= MIN_TOKENS:
            buckets.setdefault(key, []).append(it)

    parent: dict[int, int] = {}

    def find(x: int) -> int:
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for bucket in buckets.values():
        for i, a in enumerate(bucket):
            for b in bucket[i + 1:]:
                if jaccard(tokens[a.id], tokens[b.id]) >= THRESHOLD:
                    parent[find(a.id)] = find(b.id)

    groups: dict[int, list[DupItem]] = {}
    by_id = {it.id: it for it in items}
    for it in items:
        if it.id in parent:
            groups.setdefault(find(it.id), []).append(it)
    for members in groups.values():
        if len(members) < 2:
            continue
        members.sort(key=_order)
        gid, current = members[0].id, members[-1].id
        for m in members:
            result[m.id] = (gid, None if m.id == current else current)
    return result
