"""Specs 03 section 3.3 and 04 part B (AC-DUE-*)."""
from datetime import date

import pytest

from actiontrack.dates import clean_task, find_due, parse_bare_due, parse_meeting_date

D = date.fromisoformat


@pytest.mark.parametrize("text,meeting,expected", [
    ("Priya to send the revised quote to Acme by Friday", "2026-09-01", "2026-09-04"),      # AC-DUE-1 (Tue)
    ("Karan to export last quarter invoices by 10 Sep", "2026-09-03", "2026-09-10"),        # AC-DUE-2
    ("Rahul to review the schema mapping doc by Monday", "2026-09-03", "2026-09-07"),       # AC-DUE-3 (Thu)
    ("draft the test plan for invoice rounding by end of next week", "2026-09-03", "2026-09-11"),  # AC-DUE-4
    ("Lena to pull Acme's usage report by tomorrow", "2026-09-10", "2026-09-11"),           # AC-DUE-5
    ("finalise the welcome-email copy by Wed 16 Sep", "2026-09-14", "2026-09-16"),          # AC-DUE-6
    ("write the postmortem by EOD tomorrow", "2026-09-21", "2026-09-22"),                   # AC-DUE-7 (Mon)
    ("finalise the Q4 sales targets by Oct 3rd", "2026-09-30", "2026-10-03"),               # AC-DUE-8
    ("validate targets against the budget by Oct 5th", "2026-09-30", "2026-10-05"),
    ("run the customer survey, results due 15 October", "2026-09-30", "2026-10-15"),
    ("submit their Q4 goals by 7 Oct", "2026-09-30", "2026-10-07"),
    ("start SSO spike by next Tuesday", "2026-10-05", "2026-10-13"),                        # AC-DUE-10 (Mon)
    ("cut cloud costs by 10% — proposal by 2026-10-09", "2026-10-02", "2026-10-09"),   # AC-DUE-13
    ("chase Orbit Labs by Friday", "2026-10-03", "2026-10-09"),                             # AC-DUE-14 (Sat)
    ("audit colour contrast on the dashboard by Mon", "2026-09-18", "2026-09-21"),          # AC-DUE-15 (Fri)
    ("agree on the component API by Wednesday", "2026-09-18", "2026-09-23"),                # AC-DUE-22
    ("do the thing by 5 Jan", "2026-12-30", "2027-01-05"),                                  # AC-DUE-16
    ("do the thing by Friday", "2026-10-02", "2026-10-09"),                                 # AC-DUE-17 (Friday + 7)
    ("review it by EOD", "2026-10-08", "2026-10-08"),
    ("do it by end of month", "2026-10-08", "2026-10-31"),
    ("do it by end of this week", "2026-10-08", "2026-10-09"),
    ("do it by end of this week", "2026-10-10", "2026-10-16"),                              # Saturday -> next Fri
    ("do it by 2026-11-02", None, "2026-11-02"),                                            # AC-DUE-19 undated
])
def test_ac_due_resolution(text, meeting, expected):
    due = find_due(text, D(meeting) if meeting else None)
    assert due is not None and due.date == D(expected)


@pytest.mark.parametrize("text", [
    "freeze invoice edits from 9 Oct",                    # AC-DUE-11
    "schedule cutover for Saturday 10 Oct",
    "demo the portal to Acme on 2026-10-14",              # AC-DUE-12
    "cut cloud costs by 10%",                             # FR-DUE-2
    "Sam to rotate the staging credentials",
])
def test_ac_due_not_a_due_date(text):
    assert find_due(text, D("2026-09-29")) is None


def test_ac_due_9_mid_month_is_unresolved_but_kept():
    due = find_due("propose the on-call rotation by mid-October", D("2026-09-30"))
    assert due is not None and due.date is None and due.raw == "mid-October"


def test_ac_due_18_relative_dates_empty_without_meeting_date():
    due = find_due("send the slides by Friday", None)
    assert due is not None and due.raw == "Friday" and due.date is None
    due = find_due("do it by 10 Sep", None)  # no year, no meeting date -> never guess
    assert due is not None and due.date is None


def test_fr_due_1_last_by_phrase_wins_and_invalid_dates_unresolved():
    assert find_due("x by Friday, no wait by Monday", D("2026-09-01")).date == D("2026-09-07")
    assert find_due("x by 31 Nov", D("2026-09-01")).date is None


def test_clean_task_removes_due_clause_and_separators():
    text = "send revised quote to Acme — by Friday"
    assert clean_task(text, find_due(text, D("2026-09-08"))) == "send revised quote to Acme"
    text = "cut cloud costs by 10% — proposal by 2026-10-09"
    assert clean_task(text, find_due(text, D("2026-10-02"))) == "cut cloud costs by 10% — proposal"


def test_ac_due_21_table_cell_without_by():
    assert parse_bare_due("2026-10-09", D("2026-09-30")) == ("2026-10-09", D("2026-10-09"))
    assert parse_bare_due("Friday", D("2026-09-30")) == ("Friday", D("2026-10-02"))
    assert parse_bare_due("", None) == (None, None)
    assert parse_bare_due("soonish", D("2026-09-30")) == ("soonish", None)


@pytest.mark.parametrize("raw,expected", [
    ("2026-09-01", "2026-09-01"),
    ("9 September 2026", "2026-09-09"),
    ("Monday, 14 September 2026", "2026-09-14"),
    ("September 9, 2026", "2026-09-09"),
    ("sometime last week", None),
    ("2026-02-30", None),
    ("", None),
])
def test_fr_par_9_meeting_date_formats(raw, expected):
    got = parse_meeting_date(raw)
    assert (got.isoformat() if got else None) == expected


@pytest.mark.parametrize("text,meeting,expected", [
    ("Karan to circulate the offsite summary tomorrow", "2026-09-30", "2026-10-01"),   # AC-DUE-20
    ("send the deck Friday", "2026-09-01", "2026-09-04"),
    ("send the deck Friday.", "2026-09-01", "2026-09-04"),
    ("finish the audit 10 Sep", "2026-09-03", "2026-09-10"),
    ("finish the audit Wed 16 Sep", "2026-09-14", "2026-09-16"),
    ("ship it 2026-10-09", "2026-10-02", "2026-10-09"),
    ("wrap up EOD", "2026-10-08", "2026-10-08"),
])
def test_fr_due_1b_trailing_bare_expression_is_a_due_date(text, meeting, expected):
    due = find_due(text, D(meeting))
    assert due is not None and due.date == D(expected)


@pytest.mark.parametrize("text", [
    "freeze invoice edits from 9 Oct",                 # from/on/for/until/... keep excluding (FR-DUE-3)
    "schedule cutover for Saturday 10 Oct",            # suffix "10 Oct" must not be accepted either
    "demo the portal to Acme on 2026-10-14",
    "wait until Friday",
    "move the call to Friday",
    "Tomorrow",                                        # nothing before it: not a due phrase
    "tomorrow is a holiday",                           # expression is not at the end
    "prepare the Friday report now",
])
def test_fr_due_1b_blockers_and_non_trailing_are_not_due(text):
    assert find_due(text, D("2026-09-29")) is None


def test_fr_due_1b_by_phrase_still_wins_and_task_is_cleaned():
    due = find_due("send the deck by Monday, not Friday", D("2026-09-01"))
    assert due.date == D("2026-09-07")                 # explicit by-phrase takes precedence
    text = "circulate the summary tomorrow"
    assert clean_task(text, find_due(text, D("2026-09-30"))) == "circulate the summary"
