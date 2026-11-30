"""Owner resolution (specs/04 part A). Pure.

Resolves owner names as written against the meeting's attendees and the global roster.
Never guesses: more than one candidate is `ambiguous`, no candidate is `unknown`.
"""
from __future__ import annotations

import re

from .models import OwnerEntry, Person

GROUP_WORDS = {"everyone", "everybody", "all", "team", "we"}
UNASSIGNED_WORDS = {"someone", "somebody", "tbd", "nobody", "unassigned", "?"}
_INITIAL = re.compile(r"^(?P<first>\S+)\s+(?P<initial>[A-Za-z])\.?$")


def _filter(people: list[Person], first: str, initial: str | None) -> list[Person]:
    return [p for p in people
            if p.first_name.lower() == first
            and (initial is None or p.last_name.lower().startswith(initial))]


def resolve_owners(
    names: list[str], attendees: list[Person], roster: list[Person]
) -> tuple[list[OwnerEntry], list[str]]:
    """Return (owner entries, warning messages). An item always gets at least one entry."""
    if not names:
        return [OwnerEntry(0, None, "unassigned")], []
    entries: list[OwnerEntry] = []
    warnings: list[str] = []
    for pos, name in enumerate(names):
        entry, warns = _resolve_one(pos, name, attendees, roster)
        entries.append(entry)
        warnings.extend(warns)
    return entries, warnings


def _resolve_one(pos: int, raw: str, attendees: list[Person], roster: list[Person]):
    name = raw.strip().lstrip("@").strip().rstrip(":").strip()
    low = name.lower()
    if low in GROUP_WORDS:
        return OwnerEntry(pos, raw, "group"), []
    if low in UNASSIGNED_WORDS:
        return OwnerEntry(pos, raw, "unassigned"), []

    # FR-OWN / 04 step 3: a full roster name always resolves
    for p in roster:
        if p.full_name.lower() == low:
            return OwnerEntry(pos, raw, "person", person_id=p.id), []

    initial: str | None = None
    if m := _INITIAL.match(name):
        first, initial = m.group("first").lower(), m.group("initial").lower()
    elif " " not in name:
        first = low
    else:
        return OwnerEntry(pos, raw, "unknown"), [f'unknown owner "{name}"']

    in_meeting = _filter(attendees, first, initial)
    if len(in_meeting) == 1:
        return OwnerEntry(pos, raw, "person", person_id=in_meeting[0].id), []
    if len(in_meeting) > 1:
        return _ambiguous(pos, raw, name, in_meeting)

    pool = _filter(roster, first, initial)
    warns: list[str] = []
    if attendees:  # no attendee list: the file-level warning already covers it
        warns.append(f'owner "{name}" not in attendee list')
    if len(pool) == 1:
        return OwnerEntry(pos, raw, "person", person_id=pool[0].id), warns
    if len(pool) > 1:
        return _ambiguous(pos, raw, name, pool)
    return OwnerEntry(pos, raw, "unknown"), [f'unknown owner "{name}"']


def _ambiguous(pos: int, raw: str, name: str, cands: list[Person]):
    entry = OwnerEntry(pos, raw, "ambiguous", candidates=sorted(p.id for p in cands))
    names = ", ".join(p.full_name for p in sorted(cands, key=lambda p: p.full_name))
    return entry, [f'"{name}" is ambiguous ({names})']
