"""Spec 05 rules on synthetic items, pure."""
import pytest

from actiontrack.duplicates import DupItem, content_tokens, jaccard, link


def person(pid):
    return [("person", pid, None, [])]


def item(i, date, task, owners, f="f.md", line=1):
    return DupItem(i, date, f, line, task, owners)


def test_content_tokens_normalisation():
    assert content_tokens("send the revised quote to Acme") == content_tokens("send revised quote to Acme")
    assert content_tokens("freeze invoice edits from 9 Oct") == {"freeze", "invoice", "edit", "oct"}
    assert content_tokens("Acme's usage reports") == {"acme", "usage", "report"}


def test_high_confidence_links_and_latest_is_current():
    a = item(1, "2026-09-01", "send the revised quote to Acme", person(1))
    b = item(2, "2026-09-08", "send revised quote to Acme", person(1))
    c = item(3, "2026-09-15", "send the revised quote to Acme", person(1))
    res = link([c, a, b])  # input order must not matter
    assert res[1] == (1, 3) and res[2] == (1, 3) and res[3] == (1, None)


def test_low_confidence_stays_separate_rule_2():
    a = item(1, "2026-09-01", "share first wireframes", person(1))           # 2/4 = 0.5
    b = item(2, "2026-09-15", "share updated wireframes", person(1))
    assert jaccard(content_tokens(a.task), content_tokens(b.task)) == 0.5
    assert link([a, b]) == {1: (None, None), 2: (None, None)}
    plan = item(3, "2026-09-03", "draft the test plan for invoice rounding", person(2))
    run = item(4, "2026-09-29", "run the invoice rounding tests", person(2))
    assert link([plan, run])[3] == (None, None)


def test_different_owner_sets_never_link():
    a = item(1, "2026-09-01", "write acceptance tests for signup flow", person(1))
    b = item(2, "2026-09-02", "write acceptance tests for signup flow", person(2))
    assert link([a, b]) == {1: (None, None), 2: (None, None)}
    c = item(3, "2026-09-03", "write acceptance tests for signup flow", person(1) + person(2))
    assert link([a, c])[3] == (None, None)


@pytest.mark.parametrize("owners", [
    [("group", None, "Everyone", [])], [("unassigned", None, "TBD", [])], [("unknown", None, "Dave", [])],
])
def test_group_unassigned_unknown_never_link(owners):
    a, b = item(1, "2026-09-01", "review the prototype today", owners), item(2, "2026-09-02", "review the prototype today", owners)
    assert link([a, b]) == {1: (None, None), 2: (None, None)}


def test_ambiguous_links_only_with_same_first_name_and_candidates():
    amb = lambda raw, c: [("ambiguous", None, raw, c)]
    a = item(1, "2026-09-01", "sign off the cutover checklist", amb("Priya", [1, 2]))
    b = item(2, "2026-09-02", "sign off the cutover checklist", amb("Priya", [1, 2]))
    c = item(3, "2026-09-03", "sign off the cutover checklist", amb("Priya", [1, 3]))
    d = item(4, "2026-09-04", "sign off the cutover checklist", person(1))
    res = link([a, b, c, d])
    assert res[1] == (1, 2) and res[2] == (1, None)
    assert res[3] == (None, None) and res[4] == (None, None)


def test_short_tasks_never_link():
    a, b = item(1, "2026-09-01", "review the", person(1)), item(2, "2026-09-02", "review the", person(1))
    assert link([a, b]) == {1: (None, None), 2: (None, None)}


def test_transitive_and_undated_sorts_first_never_current_over_dated():
    undated = item(1, None, "book the renewal call with CTO", person(1), f="untitled.md")
    dated = item(2, "2026-09-10", "book the renewal call with CTO", person(1))
    assert link([dated, undated]) == {1: (1, 2), 2: (1, None)}


def test_same_day_ties_broken_by_file_then_line():
    a = item(1, "2026-09-01", "fix the pagination bug now", person(1), f="a.md", line=3)
    b = item(2, "2026-09-01", "fix the pagination bug now", person(1), f="a.md", line=9)
    assert link([b, a])[1] == (1, 2)
