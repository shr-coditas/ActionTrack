"""Spec 03 (AC-PAR-*). Uses the real notes (read-only) plus synthetic text."""
from datetime import date

import pytest

from actiontrack.models import ParsedNote, Skip
from actiontrack.parsing import parse_note, split_owner_names
from conftest import NOTES


def parse_real(name: str) -> ParsedNote | Skip:
    return parse_note(name, (NOTES / name).read_bytes())


def by_task(note: ParsedNote, fragment: str):
    hits = [i for i in note.items if fragment.lower() in i.raw_text.lower()]
    assert len(hits) == 1, (fragment, len(hits))
    return hits[0]


def test_ac_par_1_finance_sync_crlf_markers_and_em_dash():
    note = parse_real("2026-10-02-finance-sync.md")
    assert isinstance(note, ParsedNote) and len(note.items) == 4
    approve = by_task(note, "approve the Q4 cloud spend")
    assert approve.done is True                      # [X]
    cut = by_task(note, "cut cloud costs")
    assert cut.done is False and cut.due_date == date(2026, 10, 9)
    assert cut.task == "cut cloud costs by 10% — proposal"
    assert by_task(note, "pipeline forecast").source_kind == "checkbox"  # '+' bullet
    assert by_task(note, "board finance slide").due_date == date(2026, 10, 12)


def test_ac_par_2_offsite_has_nine_items_in_three_formats():
    note = parse_real("2026-09-30-q4-offsite.md")
    kinds = [i.source_kind for i in note.items]
    assert len(note.items) == 9
    assert kinds.count("checkbox") == 7 and kinds.count("action_line") == 1 and kinds.count("table_row") == 1
    nested = by_task(note, "validate targets")
    assert nested.owner_names == ["Karan"] and nested.due_date == date(2026, 10, 5)
    action = by_task(note, "circulate the offsite summary")
    assert action.source_kind == "action_line" and action.owner_names == ["Karan"]
    assert action.due_date == date(2026, 10, 1) and action.due_raw == "tomorrow"   # AC-DUE-20 (trailing bare expression)
    assert action.task == "circulate the offsite summary"
    row = [i for i in note.items if i.source_kind == "table_row"][0]
    assert row.owner_names == ["Anita"] and row.task == "Refresh the brand kit"
    assert row.due_date == date(2026, 10, 9) and row.done is False
    assert not any("not extracted" in m or "ACTION" in m for _, m in note.warnings)


def test_ac_par_3_blockquoted_checkbox_is_not_an_item():
    note = parse_real("2026-09-21-incident-review.md")
    assert len(note.items) == 4
    refunds = [i for i in note.items if "refund" in i.task]
    assert len(refunds) == 1 and refunds[0].due_date is None and refunds[0].due_raw is None
    assert note.title == "Incident review: billing double-charge"   # FR-PAR-6


def test_ac_par_4_security_review_ignores_fence_and_comment():
    note = parse_real("2026-10-09-security-review.md")
    texts = " | ".join(i.raw_text for i in note.items)
    assert len(note.items) == 4
    assert "Owner to remediate" not in texts and "hardware tokens" not in texts
    assert by_task(note, "revoke access").done is True


def test_ac_par_5_front_matter():
    note = parse_real("2026-09-16-standup.md")
    assert note.meeting_date == date(2026, 9, 16) and note.date_source == "frontmatter"
    assert note.attendees == ["Anita Desai", "Lena Fischer", "Meera Iyer"]
    assert len(note.items) == 2 and note.title == "Team standup"


def test_ac_par_6_long_date_formats():
    a = parse_real("2026-09-14-onboarding-flow-design.md")
    b = parse_real("2026-09-09-qa-standup.md")
    assert a.meeting_date == date(2026, 9, 14) and a.date_source == "body"
    assert b.meeting_date == date(2026, 9, 9)


def test_ac_par_7_skips_and_untitled_kept():
    assert parse_real("2026-09-09-notes-final-v2.md") == Skip("empty file")
    assert parse_real("scratch.md") == Skip("not valid UTF-8 text")
    note = parse_real("untitled.md")
    assert isinstance(note, ParsedNote)
    assert note.meeting_date is None and note.date_source == "none" and note.attendees == []
    assert [i.owner_names for i in note.items] == [["Sam"], ["Priya"]]
    assert all(i.due_date is None for i in note.items)
    assert note.items[1].due_raw == "Friday"


def test_ac_par_8_design_review_owner_forms():
    note = parse_real("2026-09-18-design-review.md")
    assert len(note.items) == 5
    handle = by_task(note, "audit colour contrast")
    assert handle.owner_names == ["anita"] and handle.due_date == date(2026, 9, 21)
    assert by_task(note, "agree on the component API").owner_names == ["Anita", "Rahul"]
    assert by_task(note, "collect user feedback").owner_names == ["Lena", "Priya"]
    assert by_task(note, "review the prototype").owner_names == ["Everyone"]
    assert by_task(note, "design-system changelog").owner_names == ["TBD"]


def test_ac_par_9_possessive_is_not_the_owner():
    note = parse_real("2026-10-07-standup.md")
    item = by_task(note, "Anita's PR")
    assert item.owner_names == ["Rahul"] and "Anita's PR" in item.task
    assert item.due_date == date(2026, 10, 8)


def test_ac_par_10_tables_need_owner_and_action_headers():
    base = "# Meeting: T\nDate: 2026-09-30\nAttendees: A B\n\n"
    ok = parse_note("x.md", (base + "| Owner | Action |\n|---|---|\n| Anita | Do it |\n").encode())
    assert len(ok.items) == 1 and ok.items[0].due_date is None
    bad = parse_note("x.md", (base + "| Name | Task |\n|---|---|\n| Anita | Do it |\n").encode())
    assert bad.items == []
    empty = parse_note("x.md", (base + "| Owner | Action |\n|---|---|\n| Anita |  |\n").encode())
    assert empty.items == [] and any("no action text" in m for _, m in empty.warnings)


def test_fr_par_14_items_collected_anywhere_and_other_bullets():
    text = "# Meeting: T\nDate: 2026-09-01\n\n* [x] Sam to do a\n   - [ ] Lena to do b by Friday\n+ [X] Anita to do c\n"
    note = parse_note("x.md", text.encode())
    assert [i.done for i in note.items] == [True, False, True]
    assert note.items[1].due_date == date(2026, 9, 4)


@pytest.mark.parametrize("text", [
    "1. [ ] Sam to do it", "[ ] Sam to do it", "- [] Sam to do it", "- [ ]no space Sam to do it",
])
def test_fr_par_14_non_items(text):
    note = parse_note("x.md", f"# Meeting: T\nDate: 2026-09-01\n\n{text}\n".encode())
    assert note.items == []


def test_fr_par_15_empty_checkbox_warns():
    note = parse_note("x.md", b"# Meeting: T\nDate: 2026-09-01\n\n- [ ]\n- [ ] Sam to do it\n")
    assert len(note.items) == 1 and any("empty action item" in m for _, m in note.warnings)


def test_masking_preserves_line_numbers_and_handles_unclosed_fence():
    text = "# Meeting: T\nDate: 2026-09-01\n\n<!--\nhidden\n- [ ] Sam to hide\n-->\n- [ ] Lena to show\n"
    note = parse_note("x.md", text.encode())
    assert [i.line_no for i in note.items] == [8]
    fenced = "# Meeting: T\nDate: 2026-09-01\n\n```\n- [ ] Sam to hide\n"
    note = parse_note("x.md", fenced.encode())
    assert note.items == [] and any("unclosed code fence" in m for _, m in note.warnings)


def test_fr_par_10_11_date_fallbacks_and_conflicts():
    note = parse_real("2026-10-03-sales-pipeline.md")
    assert note.meeting_date == date(2026, 10, 3) and note.date_source == "filename"
    assert any("sometime last week" in m for _, m in note.warnings)
    note = parse_note("2026-09-10-x.md", b"# Meeting: T\nDate: 2026-09-09\nAttendees: A B\n")
    assert note.meeting_date == date(2026, 9, 9)
    assert any("differs from filename date" in m for _, m in note.warnings)
    assert parse_note("2026-09-10-x.md", b"# Meeting: T\nAttendees: A B\n").meeting_date == date(2026, 9, 10)


def test_fr_par_7_missing_attendees_warns():
    note = parse_real("2026-09-23-standup.md")
    assert note.attendees == [] and any("no Attendees" in m for _, m in note.warnings)


def test_fr_par_1_bom_and_crlf_tolerated():
    data = b"\xef\xbb\xbf# Meeting: T\r\nDate: 2026-09-01\r\nAttendees: A B\r\n\r\n- [ ] Sam to go by Friday\r\n"
    note = parse_note("x.md", data)
    assert len(note.items) == 1 and note.title == "T" and note.items[0].due_date == date(2026, 9, 4)


@pytest.mark.parametrize("phrase,names", [
    ("Anita & Rahul", ["Anita", "Rahul"]),
    ("Lena (with Priya)", ["Lena", "Priya"]),
    ("Priya N.", ["Priya N."]),
    ("A, B and C", ["A", "B", "C"]),
])
def test_fr_own_4_owner_name_splitting(phrase, names):
    assert split_owner_names(phrase) == names


def test_no_owner_found_and_long_prefix_are_unassigned():
    text = b"# Meeting: T\nDate: 2026-09-01\n\n- [ ] Write the docs\n- [ ] one two three four five six seven to x\n"
    note = parse_note("x.md", text)
    assert [i.owner_names for i in note.items] == [[], []]
    assert sum("no owner found" in m for _, m in note.warnings) == 2


def test_fr_par_unclosed_html_comment_masks_rest_of_file_and_warns():
    text = "# Meeting: T\nDate: 2026-09-01\n\n- [ ] Sam to keep this\n<!-- never closed\n- [ ] Lena to hide this\n"
    note = parse_note("x.md", text.encode())
    assert [i.owner_names for i in note.items] == [["Sam"]]
    assert (5, "unclosed HTML comment; rest of file ignored") in note.warnings
