"""Follow-up selection and draft rendering (specs/01 section 4, specs/07). Pure: no I/O, no clock."""
from __future__ import annotations

from datetime import date

from .models import DraftContent, Item, OwnerView
from .queries import status_of


def select_items(items: list[Item], person_id: int, today: date) -> list[Item]:
    """FR-FOL-4: person among owners, not done, not superseded; overdue first, then open."""
    sel = [i for i in items
           if i.superseded_by is None and i.status == "open"
           and any(o.kind == "person" and o.person_id == person_id for o in i.owners)]

    def key(i: Item):
        overdue = status_of(i, today) == "overdue"
        return (0 if overdue else 1, i.due_date is None, i.due_date or date.max, i.id)

    return sorted(sel, key=key)


def people_with_items(items: list[Item], today: date) -> list[tuple[int, str]]:
    """(person_id, full_name) of every resolved person with at least one included item, by name."""
    seen: dict[int, str] = {}
    for i in items:
        if i.superseded_by is None and i.status == "open":
            for o in i.owners:
                if o.kind == "person":
                    seen[o.person_id] = o.person_name
    return sorted(seen.items(), key=lambda kv: kv[1])


def ambiguous_for(items: list[Item], person_id: int) -> int:
    """Open current items with an ambiguous owner entry that includes this person (FR-FOL-5)."""
    return sum(1 for i in items
               if i.superseded_by is None and i.status == "open"
               and any(o.kind == "ambiguous" and person_id in o.candidate_ids for o in i.owners))


def ambiguous_total(items: list[Item]) -> int:
    return sum(1 for i in items
               if i.superseded_by is None and i.status == "open"
               and any(o.kind == "ambiguous" for o in i.owners))


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def _due_text(i: Item, today: date) -> str:
    if i.due_date is not None:
        if status_of(i, today) == "overdue":
            n = (today - i.due_date).days
            return f"was due {i.due_date.isoformat()} ({n} day{'s' if n != 1 else ''} overdue)"
        return f"due {i.due_date.isoformat()}"
    if i.due_raw:
        return f'due "{i.due_raw}" (date unclear)'
    return "no due date"


def _from_line(i: Item) -> str:
    if i.meeting_date is None:
        return f"{i.meeting_title or i.file_name} (undated)"
    return f"{i.meeting_title or 'Untitled meeting'}, {i.meeting_date.isoformat()} ({i.file_name})"


def build_draft(person_name: str, person_id: int, items: list[Item], selected: list[Item],
                today: date) -> DraftContent:
    """FR-GML-10..12. `items` is all items (for earlier mentions); `selected` from select_items."""
    earlier: dict[int, list[str]] = {}
    for i in items:
        if i.superseded_by is not None:
            earlier.setdefault(i.superseded_by, []).append(i.file_name)

    def block(i: Item) -> list[str]:
        lines = [f"- {_cap(i.task)} — {_due_text(i, today)}", f"  From: {_from_line(i)}"]
        also = sorted({f for f in earlier.get(i.id, []) if f != i.file_name})
        if also:
            lines.append(f"  Also raised in: {', '.join(also)}")
        others = [o.person_name for o in i.owners if o.kind == "person" and o.person_id != person_id]
        if others:
            lines.append(f"  Shared with: {', '.join(others)}")
        return lines

    overdue = [i for i in selected if status_of(i, today) == "overdue"]
    open_ = [i for i in selected if status_of(i, today) != "overdue"]
    first = person_name.split()[0]
    body = [f"Hi {first},", "", "Here are your action items from recent meetings.", ""]
    for title, group in (("OVERDUE", overdue), ("OPEN", open_)):
        if group:
            body.append(f"{title} ({len(group)})")
            for i in group:
                body.extend(block(i))
            body.append("")
    body.append("Let me know if anything here is wrong or already done.")
    return DraftContent(person_name, f"Follow-up: your open action items ({len(selected)})",
                        "\n".join(body) + "\n", len(selected), len(overdue), len(open_))
