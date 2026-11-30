"""Meeting-date parsing and due-date resolution (specs/03 section 3.3, specs/04 part B).

Pure: every function takes the reference (meeting) date as a parameter.
"""
from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date, timedelta

MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
WEEKDAYS = {
    "mon": 0, "monday": 0, "tue": 1, "tues": 1, "tuesday": 1, "wed": 2, "wednesday": 2,
    "thu": 3, "thur": 3, "thurs": 3, "thursday": 3, "fri": 4, "friday": 4,
    "sat": 5, "saturday": 5, "sun": 6, "sunday": 6,
}

_MON = "|".join(sorted(MONTHS, key=len, reverse=True))
_WD = "|".join(sorted(WEEKDAYS, key=len, reverse=True))
_END = r"(?![\w%])"  # so "by 10%" never reads as a date (FR-DUE-2)


def _mk(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


# --- meeting date (FR-PAR-9..12) ---------------------------------------------
_ISO = re.compile(r"^\s*(\d{4})-(\d{2})-(\d{2})\s*$")
_DMY = re.compile(
    rf"^\s*(?:(?:{_WD})\.?,?\s+)?(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MON})\.?,?\s+(\d{{4}})\s*$", re.I)
_MDY = re.compile(
    rf"^\s*(?:(?:{_WD})\.?,?\s+)?({_MON})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})\s*$", re.I)


def parse_meeting_date(s: str) -> date | None:
    """Parse the supported body-date formats; None if unparseable or impossible."""
    s = s.strip().strip("\"'")
    if m := _ISO.match(s):
        return _mk(int(m[1]), int(m[2]), int(m[3]))
    if m := _DMY.match(s):
        return _mk(int(m[3]), MONTHS[m[2].lower()], int(m[1]))
    if m := _MDY.match(s):
        return _mk(int(m[3]), MONTHS[m[1].lower()], int(m[2]))
    return None


# --- due expressions (04 section B2) -----------------------------------------
@dataclass
class Expr:
    kind: str
    end: int  # end offset of the match in the searched text
    wd: int | None = None
    day: int | None = None
    month: int | None = None
    year: int | None = None
    iso: date | None = None


_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("iso", re.compile(rf"(\d{{4}})-(\d{{2}})-(\d{{2}}){_END}")),
    ("eod_tomorrow", re.compile(rf"eod\s+tomorrow{_END}", re.I)),
    ("eom", re.compile(rf"end\s+of\s+(?:the\s+)?month{_END}", re.I)),
    ("eonw", re.compile(rf"end\s+of\s+next\s+week{_END}", re.I)),
    ("eotw", re.compile(rf"end\s+of\s+(?:this\s+)?week{_END}", re.I)),
    ("next_wd", re.compile(rf"next\s+({_WD})\.?{_END}", re.I)),
    ("wd_dm", re.compile(
        rf"({_WD})\.?,?\s+(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MON})\.?(?:,?\s+(\d{{4}}))?{_END}", re.I)),
    ("dm", re.compile(rf"(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MON})\.?(?:,?\s+(\d{{4}}))?{_END}", re.I)),
    ("md", re.compile(rf"({_MON})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?{_END}", re.I)),
    ("wd", re.compile(rf"({_WD}){_END}", re.I)),
    ("tomorrow", re.compile(rf"tomorrow{_END}", re.I)),
    ("eod", re.compile(rf"(?:eod|today){_END}", re.I)),
]

# Looks like a date but is outside the supported table -> kept raw, unresolved (FR-DUE-4)
_DATELIKE = re.compile(
    rf"(?:(?:mid|early|late)[-\s]*(?:{_MON})\b|end\s+of\s+\w+(?:\s+\w+)?|q[1-4]\b|"
    rf"next\s+(?:week|month|quarter|year)\b|(?:{_MON})\b(?=\s*(?:$|[,;.)—–])))",
    re.I,
)


def match_expr(text: str, pos: int = 0) -> Expr | None:
    """Match a supported due expression starting exactly at pos."""
    for kind, rx in _PATTERNS:
        m = rx.match(text, pos)
        if not m:
            continue
        e = Expr(kind, m.end())
        g = m.groups()
        if kind == "iso":
            e.iso = _mk(int(g[0]), int(g[1]), int(g[2]))
        elif kind in ("next_wd", "wd"):
            e.wd = WEEKDAYS[g[0].lower()]
        elif kind == "wd_dm":
            e.wd, e.day, e.month = WEEKDAYS[g[0].lower()], int(g[1]), MONTHS[g[2].lower()]
            e.year = int(g[3]) if g[3] else None
        elif kind == "dm":
            e.day, e.month = int(g[0]), MONTHS[g[1].lower()]
            e.year = int(g[2]) if g[2] else None
        elif kind == "md":
            e.month, e.day = MONTHS[g[0].lower()], int(g[1])
            e.year = int(g[2]) if g[2] else None
        return e
    return None


def _monday_next_week(m: date) -> date:
    return m - timedelta(days=m.weekday()) + timedelta(days=7)


def resolve_expr(e: Expr, m: date | None) -> date | None:
    """Resolve an expression against meeting date m. None when m is needed but unknown (FR-DUE-5b)."""
    k = e.kind
    if k == "iso":
        return e.iso
    if k in ("dm", "md", "wd_dm"):
        if e.year is not None:
            return _mk(e.year, e.month, e.day)
        if m is None:
            return None
        # FR-DUE-6: closest occurrence to the meeting date
        cands = [d for y in (m.year - 1, m.year, m.year + 1) if (d := _mk(y, e.month, e.day))]
        return min(cands, key=lambda d: abs((d - m).days)) if cands else None
    if m is None:
        return None
    if k == "wd":  # first such weekday strictly after the meeting day
        return m + timedelta(days=((e.wd - m.weekday()) % 7) or 7)
    if k == "next_wd":  # that weekday in the following Mon-Sun week
        return _monday_next_week(m) + timedelta(days=e.wd)
    if k in ("tomorrow", "eod_tomorrow"):
        return m + timedelta(days=1)
    if k == "eod":
        return m
    if k == "eonw":
        return _monday_next_week(m) + timedelta(days=4)
    if k == "eotw":
        if m.weekday() >= 5:
            return _monday_next_week(m) + timedelta(days=4)
        return m - timedelta(days=m.weekday()) + timedelta(days=4)
    if k == "eom":
        return date(m.year, m.month, calendar.monthrange(m.year, m.month)[1])
    return None


@dataclass
class Due:
    raw: str  # the expression as written, e.g. "Wed 16 Sep"
    date: date | None
    start: int  # span of the whole "by <expr>" in the searched text
    end: int


_INTRO = re.compile(r"\b(?:by|due)\s+", re.I)


def find_due(text: str, m: date | None) -> Due | None:
    """Last `by|due <expression>` in text (FR-DUE-1..4); None if there is none."""
    found: Due | None = None
    for intro in _INTRO.finditer(text):
        p = intro.end()
        e = match_expr(text, p)
        if e is not None:
            found = Due(text[p:e.end].strip(), resolve_expr(e, m), intro.start(), e.end)
            continue
        dl = _DATELIKE.match(text, p)
        if dl:
            found = Due(dl.group(0).strip(), None, intro.start(), p + len(dl.group(0).rstrip()))
    if found is None:
        found = _trailing_bare(text, m)
    return found


# FR-DUE-1b (decision I1): a recognised expression at the very end of the task counts as due without
# `by`/`due`, unless the word before it marks it as something else (`from 9 Oct`, `on 2026-10-14`, ...).
_BARE_BLOCKERS = frozenset("from on for until till since at in of after before than to".split())


def _trailing_bare(text: str, m: date | None) -> Due | None:
    end = len(text.rstrip().rstrip(".,;!"))
    for tok in re.finditer(r"\S+", text):
        p = tok.start()
        if p >= end:
            break
        e = match_expr(text, p)
        if e is None or e.end != end:
            continue
        before = text[:p].split()
        # Earliest start that reaches the end wins; if it is blocked we stop (never accept a suffix of it).
        if not before or before[-1].lower().strip(",;:()") in _BARE_BLOCKERS:
            return None
        return Due(text[p:e.end].strip(), resolve_expr(e, m), p, e.end)
    return None


_EMPTY_CELLS = {"", "-", "—", "–", "n/a", "tbd"}


def parse_bare_due(cell: str, m: date | None) -> tuple[str | None, date | None]:
    """Due cell of a table row: an expression with an optional leading by/due (FR-DUE-5)."""
    c = cell.strip()
    if c.lower() in _EMPTY_CELLS:
        return None, None
    c2 = re.sub(r"^(?:by|due)\s+", "", c, flags=re.I)
    e = match_expr(c2, 0)
    if e is not None and c2[e.end:].strip() == "":
        return c, resolve_expr(e, m)
    return c, None


def clean_task(text: str, due: Due | None) -> str:
    """Remove the matched due clause and dangling separators (03 section 3.5 step 3)."""
    if due is not None:
        text = text[:due.start] + " " + text[due.end:]
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"^[\s,;:—–-]+", "", text)
    text = re.sub(r"[\s,;:—–-]+$", "", text)
    return text.strip()
