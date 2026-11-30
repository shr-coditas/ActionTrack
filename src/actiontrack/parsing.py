"""Meeting note parsing (specs/03). Pure: bytes in, ParsedNote or Skip out.

Pipeline: classify -> front matter/header -> meeting date -> mask -> extract -> split owner/task/due.
Owner *resolution* is not done here (owners.py); names are returned exactly as written.
"""
from __future__ import annotations

import re
from datetime import date

from .dates import clean_task, find_due, parse_bare_due, parse_meeting_date
from .models import ParsedItem, ParsedNote, Skip

# FR-PAR-13: checkbox item; bullet - * +, any indent, x/X = done
_CHECKBOX = re.compile(r"^\s*[-*+]\s+\[( |x|X)\]\s+(?P<text>\S.*)$")
_CHECKBOX_EMPTY = re.compile(r"^\s*[-*+]\s+\[( |x|X)\]\s*$")
# 03 section 3.4: ACTION lines (D6)
_ACTION = re.compile(r"^\s*(?:[-*+]\s+)?ACTION\s*:\s*(?P<text>\S.*)$", re.I)
_FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
_BLOCKQUOTE = re.compile(r"^\s*>")
_COMMENT = re.compile(r"<!--.*?-->", re.S)
_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
_H1_MEETING = re.compile(r"^#\s+Meeting\s*:\s*(?P<title>.*\S)\s*$")
_H2 = re.compile(r"^##\s")
_KV = re.compile(r"^\s*(?P<key>[A-Za-z_]+)\s*:\s*(?P<val>.*?)\s*$")
_FILENAME_DATE = re.compile(r"^(\d{4}-\d{2}-\d{2})")
_HANDLE_COLON = re.compile(r"^@(?P<h>[\w.\-]+)\s*:\s*(?P<task>\S.*)$")
_HANDLE_SPACE = re.compile(r"^@(?P<h>[\w.\-]+)\s+(?P<task>\S.*)$")
_OWNER_TO = re.compile(r"^(?P<owner>.+?)\s+to\s+(?P<task>\S.*)$", re.I)
_WITH = re.compile(r"\(\s*with\s+([^)]*)\)", re.I)
_NAME_SPLIT = re.compile(r"\s*&\s*|\s+and\s+|\s*,\s*|\s*\+\s*", re.I)

Warning = tuple[int | None, str]


def split_owner_names(phrase: str) -> list[str]:
    """`Anita & Rahul`, `Lena (with Priya)`, `@anita`, `Priya N.` -> names as written (FR-OWN-4)."""
    phrase = _WITH.sub(lambda m: " & " + m.group(1), phrase)
    names = []
    for part in _NAME_SPLIT.split(phrase):
        part = part.strip().strip(":").strip()
        if part:
            names.append(part)
    return names


def _split_owner_task(text: str) -> tuple[list[str], str] | None:
    """Return (owner_names, task_text) or None when no owner prefix is found (03 section 3.5)."""
    for rx in (_HANDLE_COLON, _HANDLE_SPACE):
        if m := rx.match(text):
            task = re.sub(r"^to\s+", "", m.group("task"), flags=re.I)
            return [m.group("h")], task
    if m := _OWNER_TO.match(text):
        owner = m.group("owner")
        if 1 <= len(owner.split()) <= 6:
            return split_owner_names(owner), m.group("task")
    return None


def _mask(lines: list[str]) -> tuple[list[str], list[bool], list[Warning]]:
    """Blank out HTML comments (keeping line numbers), then flag fenced/blockquote lines invisible."""
    warnings: list[Warning] = []
    text = "\n".join(lines)
    text = _COMMENT.sub(lambda m: "\n" * m.group(0).count("\n"), text)
    if "<!--" in text:  # unclosed comment masks the rest of the file
        i = text.index("<!--")
        text = text[:i] + "\n" * text[i:].count("\n")
        warnings.append((text[:i].count("\n") + 1, "unclosed HTML comment; rest of file ignored"))
    out = text.split("\n")
    visible = [True] * len(out)
    fence: tuple[str, int] | None = None
    fence_start = 0
    for i, line in enumerate(out):
        if fence is not None:
            visible[i] = False
            s = line.strip()
            if s and set(s) == {fence[0]} and len(s) >= fence[1]:
                fence = None
            continue
        if m := _FENCE.match(line):
            fence = (m.group(1)[0], len(m.group(1)))
            fence_start = i + 1
            visible[i] = False
            continue
        if _BLOCKQUOTE.match(line):
            visible[i] = False
    if fence is not None:
        warnings.append((fence_start, f"unclosed code fence from line {fence_start}"))
    return out, visible, warnings


def _cells(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def _parse_attendees(val: str) -> list[str]:
    val = val.strip()
    if val.startswith("[") and val.endswith("]"):
        val = val[1:-1]
    seen: dict[str, str] = {}
    for part in val.split(","):
        name = part.strip().strip("\"'").strip()
        if name:
            seen.setdefault(name.lower(), name)
    return list(seen.values())


def parse_note(file_name: str, raw: bytes) -> ParsedNote | Skip:
    # --- 3.1 classification
    if b"\x00" in raw:
        return Skip("not valid UTF-8 text")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return Skip("not valid UTF-8 text")
    if not text.strip():
        return Skip("empty file")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    warnings: list[Warning] = []

    # --- 3.2 header: front matter (wins) or plain header lines before the first "##"
    fm: dict[str, str] = {}
    body_start = 0
    if lines[0].strip() == "---":
        for j in range(1, len(lines)):
            if lines[j].strip() == "---":
                for ln in lines[1:j]:
                    if m := _KV.match(ln):
                        fm[m.group("key").lower()] = m.group("val")
                body_start = j + 1
                break

    lines, visible, mask_warnings = _mask(lines)
    warnings.extend(mask_warnings)
    for i in range(body_start):
        visible[i] = False  # front matter is never item text

    plain: dict[str, str] = {}
    title_h1: str | None = None
    for i in range(body_start, len(lines)):
        ln = lines[i]
        if _H2.match(ln):
            break
        if title_h1 is None and (m := _H1_MEETING.match(ln)):
            title_h1 = m.group("title")
            continue
        if m := _KV.match(ln):
            k = m.group("key").lower()
            if k in ("date", "attendees") and k not in plain:
                plain[k] = m.group("val")

    title = fm.get("title") or title_h1
    date_raw = fm["date"] if "date" in fm else plain.get("date")
    date_from_fm = "date" in fm
    att_raw = fm["attendees"] if "attendees" in fm else plain.get("attendees")

    # --- 3.3 meeting date
    fn_date: date | None = None
    if m := _FILENAME_DATE.match(file_name):
        fn_date = parse_meeting_date(m.group(1))
    meeting_date: date | None
    if date_raw is not None and date_raw.strip():
        body_date = parse_meeting_date(date_raw)
        if body_date is not None:
            meeting_date = body_date
            date_source = "frontmatter" if date_from_fm else "body"
            if fn_date is not None and fn_date != body_date:
                warnings.append((None, f"Date {body_date.isoformat()} differs from filename date "
                                       f"{fn_date.isoformat()}; using Date"))
        elif fn_date is not None:
            meeting_date, date_source = fn_date, "filename"
            warnings.append((None, f'Date "{date_raw.strip()}" not recognised; '
                                   f"using filename date {fn_date.isoformat()}"))
        else:
            meeting_date, date_source = None, "none"
            warnings.append((None, f'Date "{date_raw.strip()}" not recognised'))
    elif fn_date is not None:
        meeting_date, date_source = fn_date, "filename"
    else:
        meeting_date, date_source = None, "none"

    attendees = _parse_attendees(att_raw) if att_raw else []
    if not attendees:
        warnings.append((None, "no Attendees; owners resolved against all known people"))

    # --- 3.4 extraction
    items: list[ParsedItem] = []

    def add_text_item(kind: str, line_no: int, raw_text: str, text: str, done: bool) -> None:
        split = _split_owner_task(text)
        if split is None:
            owners, task_text = [], text
            warnings.append((line_no, "no owner found"))
        else:
            owners, task_text = split
        due = find_due(task_text, meeting_date)
        task = clean_task(task_text, due)
        if due is not None and due.date is None and meeting_date is not None:
            warnings.append((line_no, f'due "{due.raw}" not resolved'))
        items.append(ParsedItem(kind, line_no, raw_text, task or task_text.strip(), owners,
                                due.raw if due else None, due.date if due else None, done))

    table: dict | None = None
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        line_no = i + 1
        if not visible[i]:
            table = None
            i += 1
            continue
        stripped = line.strip()
        if stripped.startswith("|"):
            if table is None:
                hdr = [c.lower() for c in _cells(line)]
                if ("owner" in hdr and "action" in hdr and i + 1 < n and visible[i + 1]
                        and _TABLE_SEP.match(lines[i + 1])):
                    due_idx = next((k for k, c in enumerate(hdr) if c in ("due", "due date")), None)
                    table = {"owner": hdr.index("owner"), "action": hdr.index("action"), "due": due_idx}
                    i += 2
                    continue
            else:
                cells = _cells(line)

                def cell(idx: int | None) -> str:
                    return cells[idx] if idx is not None and idx < len(cells) else ""

                action = cell(table["action"])
                if not action:
                    warnings.append((line_no, "table row has no action text"))
                else:
                    due_raw, due_date = parse_bare_due(cell(table["due"]), meeting_date)
                    if due_raw and due_date is None and meeting_date is not None:
                        warnings.append((line_no, f'due "{due_raw}" not resolved'))
                    items.append(ParsedItem("table_row", line_no, stripped, action,
                                            split_owner_names(cell(table["owner"])),
                                            due_raw, due_date, False))
                i += 1
                continue
            i += 1
            continue
        table = None
        if m := _CHECKBOX.match(line):
            add_text_item("checkbox", line_no, m.group("text").strip(), m.group("text").strip(),
                          m.group(1) in ("x", "X"))
        elif _CHECKBOX_EMPTY.match(line):
            warnings.append((line_no, "empty action item"))
        elif m := _ACTION.match(line):
            add_text_item("action_line", line_no, m.group("text").strip(), m.group("text").strip(), False)
        i += 1

    if meeting_date is None and not items:  # FR-PAR-5: nothing to record
        return Skip("no action items and no meeting date")
    return ParsedNote(title, meeting_date, date_source, attendees, items, warnings)
