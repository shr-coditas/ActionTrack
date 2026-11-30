"""Plain data containers shared across modules (specs/02, specs/08 section 2)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass
class ParsedItem:
    source_kind: str  # checkbox | action_line | table_row
    line_no: int
    raw_text: str
    task: str
    owner_names: list[str]  # owner words as written, split per FR-OWN-4
    due_raw: str | None
    due_date: date | None
    done: bool


@dataclass
class ParsedNote:
    title: str | None
    meeting_date: date | None
    date_source: str  # body | frontmatter | filename | none
    attendees: list[str]
    items: list[ParsedItem]
    warnings: list[tuple[int | None, str]] = field(default_factory=list)  # (line_no, message)


@dataclass
class Skip:
    reason: str


@dataclass
class Person:
    id: int
    full_name: str
    first_name: str
    last_name: str


@dataclass
class OwnerEntry:
    position: int
    owner_raw: str | None
    kind: str  # person | ambiguous | group | unassigned | unknown
    person_id: int | None = None
    candidates: list[int] = field(default_factory=list)


@dataclass
class OwnerView:
    """An owner entry joined with people names, for display and matching."""

    kind: str
    owner_raw: str | None
    person_id: int | None
    person_name: str | None
    first_name: str | None
    candidate_ids: list[int]
    candidate_names: list[str]


@dataclass
class Item:
    id: int
    meeting_id: int
    file_name: str
    meeting_title: str | None
    meeting_date: date | None
    line_no: int
    source_kind: str
    raw_text: str
    task: str
    due_raw: str | None
    due_date: date | None
    status: str  # open | done
    group_id: int | None
    superseded_by: int | None
    owners: list[OwnerView]


@dataclass
class DraftContent:
    person_name: str
    subject: str
    body: str
    n_items: int
    n_overdue: int
    n_open: int


@dataclass
class IngestReport:
    ingested: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)  # (file, reason)
    warnings: list[tuple[str, int | None, str]] = field(default_factory=list)  # (file, line, msg)
    undated: list[tuple[str, int, int]] = field(default_factory=list)  # (file, n_items, n_with_valid_due)
    total_items: int = 0
