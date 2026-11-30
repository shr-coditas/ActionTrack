"""`list` filtering, sorting and status derivation (specs/01 section 2). Pure: takes `today`."""
from __future__ import annotations

from datetime import date

from .models import Item


def status_of(item: Item, today: date) -> str:
    """open | overdue | done. Overdue is derived, never stored (AC-DB-5)."""
    if item.status == "done":
        return "done"
    if item.due_date is not None and item.due_date < today:
        return "overdue"
    return "open"


def _norm(s: str) -> str:
    return " ".join(s.lower().replace("@", "").split())


def matches_owner(item: Item, arg: str) -> bool:
    """Full name: any owner that person. Bare first name: resolved people with that first name plus
    ambiguous entries for that first name (FR list --owner)."""
    a = _norm(arg)
    for o in item.owners:
        if o.kind == "person":
            if " " in a:
                if _norm(o.person_name or "") == a:
                    return True
            elif (o.first_name or "").lower() == a:
                return True
        elif o.kind == "ambiguous" and " " not in a:
            raw_first = _norm(o.owner_raw or "").split(" ")[0]
            if raw_first == a:
                return True
    return False


def filter_items(items: list[Item], today: date, owner: str | None = None, status: str | None = None,
                 due_before: date | None = None) -> list[Item]:
    out = []
    for it in items:
        if owner is not None and not matches_owner(it, owner):
            continue
        if status is not None and status_of(it, today) != status:
            continue
        if due_before is not None and not (it.due_date is not None and it.due_date < due_before):
            continue
        out.append(it)
    return out


def sort_items(items: list[Item]) -> list[Item]:
    """FR-LST-4: due ascending, no/unresolved due last, then id."""
    return sorted(items, key=lambda i: (i.due_date is None, i.due_date or date.max, i.id))
