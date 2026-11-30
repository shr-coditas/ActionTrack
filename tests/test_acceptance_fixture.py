"""Acceptance criteria asserted against the real notes/ folder (owners 04A, due 04B, duplicates 05, errors 06)."""
from datetime import date

from conftest import NOTES, find

D = date.fromisoformat


def owner_names(item):
    return [o.person_name for o in item.owners]


# ---- owners (spec 04 part A) ---------------------------------------------------
def test_ac_own_1_2_3_single_candidates_and_initials(fixture_items):
    assert owner_names(find(fixture_items, "2026-09-01", "revised quote")) == ["Priya Nair"]
    assert owner_names(find(fixture_items, "2026-09-01", "set up the staging")) == ["Rahul Mehta"]
    assert owner_names(find(fixture_items, "2026-09-03", "review the schema mapping")) == ["Rahul Verma"]
    assert owner_names(find(fixture_items, "2026-09-03", "draft the test plan")) == ["Priya Shah"]
    assert owner_names(find(fixture_items, "2026-09-08", "Priya N.")) == ["Priya Nair"]
    assert owner_names(find(fixture_items, "2026-09-29", "Priya S.")) == ["Priya Shah"]
    assert owner_names(find(fixture_items, "2026-09-29", "Priya N.")) == ["Priya Nair"]
    assert owner_names(find(fixture_items, "2026-09-02", "repo access")) == ["Rahul Mehta"]
    assert owner_names(find(fixture_items, "2026-09-30-standup", "Q4 roadmap")) == ["Priya Nair"]


def test_ac_own_4_exactly_seven_ambiguous_items(fixture_items):
    ambiguous = {(i.file_name, i.raw_text) for i in fixture_items if any(o.kind == "ambiguous" for o in i.owners)}
    assert ambiguous == {
        ("2026-09-17-billing-migration-sync.md", "Priya to sign off the cutover checklist by Monday"),
        ("2026-10-08-billing-go-no-go.md", "Priya to circulate the go/no-go summary by EOD"),
        ("2026-09-30-q4-offsite.md", "Priya to own the hiring plan for the two QA roles"),
        ("2026-09-30-q4-offsite.md", "Rahul to prepare the architecture overview by Friday"),
        ("2026-10-07-standup.md", "Rahul to review Anita's PR by tomorrow"),
        ("2026-09-23-standup.md", "Rahul to rebase the feature branch by Thursday"),
        ("untitled.md", "Priya to send the slides by Friday"),
    }
    amb = find(fixture_items, "2026-09-17", "sign off the cutover")
    assert amb.owners[0].candidate_names == ["Priya Nair", "Priya Shah"]
    assert amb.owners[0].person_id is None                 # D5: assigned to nobody


def test_ac_own_5_no_attendees_standup(fixture_items):
    assert owner_names(find(fixture_items, "2026-09-23", "rotate the staging")) == ["Sam Okafor"]
    assert find(fixture_items, "2026-09-23", "rebase").owners[0].kind == "ambiguous"


def test_ac_own_6_group_and_unassigned(fixture_items):
    assert find(fixture_items, "2026-09-30-q4", "submit their Q4 goals").owners[0].kind == "group"
    assert find(fixture_items, "2026-10-01", "Team to decide").owners[0].kind == "group"
    assert find(fixture_items, "2026-09-10", "Someone to update").owners[0].kind == "unassigned"
    assert find(fixture_items, "2026-09-18", "TBD to write").owners[0].kind == "unassigned"


def test_ac_own_7_8_multiple_owners(fixture_items):
    both = find(fixture_items, "2026-09-18", "agree on the component API")
    assert owner_names(both) == ["Anita Desai", "Rahul Mehta"] and both.due_date == D("2026-09-23")
    assert owner_names(find(fixture_items, "2026-09-18", "collect user feedback")) == ["Lena Fischer", "Priya Nair"]


def test_every_fixture_item_has_an_owner_entry_and_no_unknowns(fixture_items):
    assert all(i.owners for i in fixture_items)
    assert not any(o.kind == "unknown" for i in fixture_items for o in i.owners)


# ---- due dates (spec 04 part B) on real lines ---------------------------------
def test_ac_due_on_real_notes(fixture_items):
    due = lambda f, frag: find(fixture_items, f, frag).due_date
    assert due("2026-09-01", "revised quote") == D("2026-09-04")
    assert due("2026-09-03", "export last quarter") == D("2026-09-10")
    assert due("2026-09-03", "schema mapping") == D("2026-09-07")
    assert due("2026-09-03", "test plan") == D("2026-09-11")
    assert due("2026-09-10", "usage report") == D("2026-09-11")
    assert due("2026-09-14", "welcome-email") == D("2026-09-16")
    assert due("2026-09-21", "postmortem") == D("2026-09-22")
    assert due("2026-09-30-q4", "Q4 sales targets") == D("2026-10-03")
    assert due("2026-09-30-q4", "customer survey") == D("2026-10-15")
    assert due("2026-10-05", "SSO spike") == D("2026-10-13")
    assert due("2026-10-02", "cut cloud costs") == D("2026-10-09")
    assert due("2026-10-03", "Orbit Labs") == D("2026-10-09")
    assert due("2026-09-18", "audit colour") == D("2026-09-21")


def test_ac_due_9_11_12_not_due_or_unresolved(fixture_items):
    mid = find(fixture_items, "2026-09-30-q4", "on-call rotation")
    assert mid.due_date is None and mid.due_raw == "mid-October"
    for f, frag in [("2026-09-29", "freeze invoice edits"), ("2026-09-29", "schedule cutover"),
                    ("2026-10-06", "demo the portal")]:
        it = find(fixture_items, f, frag)
        assert it.due_date is None and it.due_raw is None, (f, frag)
    bare = find(fixture_items, "2026-09-30-q4", "circulate the offsite summary")      # AC-DUE-20
    assert bare.due_date == D("2026-10-01") and bare.due_raw == "tomorrow"


def test_ac_due_18_undated_note_relative_date_left_empty(fixture_items):
    slides = find(fixture_items, "untitled", "send the slides")
    assert slides.due_date is None and slides.due_raw == "Friday" and slides.meeting_date is None


def test_ac_par_2_offsite_table_and_action_line_items(fixture_items):
    row = find(fixture_items, "2026-09-30-q4", "Refresh the brand kit")
    assert row.source_kind == "table_row" and owner_names(row) == ["Anita Desai"] and row.due_date == D("2026-10-09")
    action = find(fixture_items, "2026-09-30-q4", "circulate the offsite summary")
    assert action.source_kind == "action_line" and owner_names(action) == ["Karan Joshi"]


# ---- duplicates (spec 05) -----------------------------------------------------
def group_of(items, *pairs):
    return [find(items, f, frag) for f, frag in pairs]


def assert_linked(items, current_index=-1):
    gids = {i.group_id for i in items}
    assert len(gids) == 1 and None not in gids, [i.file_name for i in items]
    current = items[current_index]
    assert current.superseded_by is None
    assert all(i.superseded_by == current.id for i in items if i is not current)


def test_ac_dup_1_quote_to_acme(fixture_items):
    a, b, c = group_of(fixture_items, ("2026-09-01", "revised quote"), ("2026-09-08", "revised quote"),
                       ("2026-09-15", "revised quote"))
    assert_linked([a, b, c])
    assert c.status == "done"
    assert all(i.owners[0].person_name == "Priya Nair" for i in (a, b, c))


def test_ac_dup_2_wireframes_only_identical_wording_links(fixture_items):
    first, mid, last = group_of(fixture_items, ("2026-09-01", "wireframes"), ("2026-09-15", "wireframes"),
                                ("2026-09-22", "wireframes"))
    assert_linked([mid, last])
    assert first.group_id is None and first.superseded_by is None      # rule 2: stays separate
    assert last.status == "open" and last.due_date == D("2026-09-24")


def test_ac_dup_3_freeze_invoice_edits(fixture_items):
    assert_linked(group_of(fixture_items, ("2026-09-29", "freeze invoice"), ("2026-10-08", "freeze invoice")))


def test_ac_dup_4_book_the_cto_call(fixture_items):
    items = group_of(fixture_items, ("2026-09-10", "CTO"), ("2026-09-28", "CTO"), ("2026-10-14", "CTO"))
    assert_linked(items)
    assert items[-1].status == "done"


def test_ac_dup_5_deploy_beta(fixture_items):
    items = group_of(fixture_items, ("2026-10-01", "deploy the beta"), ("2026-10-06", "deploy the beta"),
                     ("2026-10-13", "deploy the beta"))
    assert_linked(items)
    assert items[-1].status == "done"


def test_ac_dup_6_no_due_date_inheritance(fixture_items):
    old, new = group_of(fixture_items, ("2026-09-03", "schema mapping"), ("2026-09-17", "schema mapping"))
    assert_linked([old, new])
    assert old.due_date == D("2026-09-07") and new.due_date is None and new.status == "open"


def test_ac_dup_7_plan_and_run_are_not_linked(fixture_items):
    plan, run_ = group_of(fixture_items, ("2026-09-03", "test plan"), ("2026-09-29", "rounding tests"))
    assert plan.group_id is None and run_.group_id is None


def test_ac_dup_8_ambiguous_links_to_nothing(fixture_items):
    assert find(fixture_items, "2026-09-17", "sign off the cutover").group_id is None


def test_ac_dup_9_customer_quotes(fixture_items):
    a, b, pub = group_of(fixture_items, ("2026-09-14", "customer quotes"), ("2026-09-24", "customer quotes"),
                         ("2026-10-05", "customer quotes"))
    assert_linked([a, b])
    assert pub.group_id is None


def test_ac_dup_priyas_never_merge(fixture_items):
    nair = [i for i in fixture_items if i.group_id and owner_names(i) == ["Priya Nair"]]
    shah = [i for i in fixture_items if i.group_id and owner_names(i) == ["Priya Shah"]]
    assert {i.group_id for i in nair}.isdisjoint({i.group_id for i in shah})


# ---- errors (spec 06) ---------------------------------------------------------
def test_ac_err_1_fixture_ingest_messages(run, tmp_path):
    code, out, err = run("--db", tmp_path / "a.db", "ingest", NOTES)
    lines = err.splitlines()
    assert code == 0
    assert sum(l.startswith("skip:") for l in lines) == 2
    assert "WARNING: untitled.md has no identifiable meeting date." in lines
    assert "Extracted 2 action items." in lines
    assert "- 0 items have a valid due date." in lines
    assert "- 2 items have unknown due dates." in lines
    assert any(l.startswith("warn: 2026-10-03-sales-pipeline.md:") and "using filename date 2026-10-03" in l
               or l.startswith("warn: 2026-10-03-sales-pipeline.md: Date") for l in lines)
    assert any(l.startswith("warn: 2026-09-23-standup.md: no Attendees") for l in lines)
    assert not any("not extracted" in l or "unsupported" in l for l in lines)
    assert any("2026-09-17-billing-migration-sync.md:9" in l and "ambiguous" in l for l in lines)
