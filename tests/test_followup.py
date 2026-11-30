"""Spec 01 section 4 and spec 07 (AC-FOL-*, AC-GML-1/3/7/8/9)."""
from __future__ import annotations

import json
import re
from datetime import date

import pytest

from actiontrack import db, followup as fu, repository as repo
from actiontrack.gmail import RunResult
from conftest import find, write_notes
from test_gmail import FakeRunner, payload

TODAY = "2026-10-20"
D = date.fromisoformat(TODAY)


@pytest.fixture
def dbp(db_copy):
    return db_copy


def blocks(out: str) -> list[str]:
    return [b for b in out.split("-" * 60 + "\n")]


def test_ac_fol_1_dry_run_for_one_person(run, dbp, fixture_items):
    runner = FakeRunner()
    code, out, err = run("--db", dbp, "--today", TODAY, "followup", "Priya Nair", "--dry-run", runner=runner)
    assert code == 0 and runner.calls == []                      # AC-GML-1: nothing spawned
    selected = fu.select_items(fixture_items, next(
        o.person_id for i in fixture_items for o in i.owners if o.person_name == "Priya Nair"), D)
    assert selected and out.startswith("To: (none)\nSubject: Follow-up: your open action items (")
    assert f"({len(selected)})" in out.splitlines()[1]
    assert "OVERDUE (" in out and "OPEN (" in out
    bullets = [l for l in out.splitlines() if l.startswith("- ")]
    assert len(bullets) == len(selected)
    assert "sign off the cutover checklist" not in out           # ambiguous never included
    assert "revised quote" not in out                            # done / superseded not included
    assert "ambiguous items may also belong to Priya Nair and were not included" in err


def test_followup_body_details(run, dbp):
    _, out, _ = run("--db", dbp, "--today", TODAY, "followup", "Priya Nair", "--dry-run")
    assert out.splitlines()[3].startswith("Hi Priya,")
    assert "- Write the beta test checklist — was due 2026-10-08 (12 days overdue)" in out
    assert "  From: Quote portal weekly, 2026-10-06 (2026-10-06-quote-portal-weekly.md)" in out
    assert "- Prepare the renewal one-pager — no due date" in out
    assert "  Also raised in: 2026-09-28-acme-renewal-checkin.md" in out
    assert "- Collect beta feedback from Acme — due 2026-10-20" in out
    assert out.index("OVERDUE") < out.index("OPEN") < out.index("Collect beta feedback")
    assert out.rstrip().endswith("Let me know if anything here is wrong or already done.")


def test_ac_fol_2_first_name_matching_two_people(run, dbp):
    code, _, err = run("--db", dbp, "followup", "Priya", "--dry-run")
    assert code == 2 and 'matches Priya Nair, Priya Shah; use the full name' in err


def test_ac_fol_3_nothing_to_follow_up_never_calls_connector(run, tmp_path):
    folder = write_notes(tmp_path / "n", {
        "2026-09-02-a.md": "# Meeting: T\nDate: 2026-09-02\nAttendees: Sam Okafor\n\n- [x] Sam to do it\n"})
    db_path = tmp_path / "a.db"
    run("--db", db_path, "ingest", folder)
    runner = FakeRunner()
    code, out, _ = run("--db", db_path, "--today", TODAY, "followup", "Sam", runner=runner)
    assert code == 0 and out.strip() == "Nothing to follow up for Sam Okafor." and runner.calls == []   # AC-GML-3


def test_ac_fol_4_connector_failure_prints_the_draft(run, dbp):
    runner = FakeRunner(RunResult(1, "", "not logged in"))
    code, out, err = run("--db", dbp, "--today", TODAY, "followup", "Karan Joshi", runner=runner)
    assert code == 1 and "error: could not create Gmail draft: claude exited with status 1" in err
    assert "Subject: Follow-up: your open action items (" in out and "Hi Karan," in out


def test_ac_fol_5_exactly_one_of_owner_or_all(run, dbp):
    assert run("--db", dbp, "followup")[0] == 2
    assert run("--db", dbp, "followup", "Sam Okafor", "--all")[0] == 2


def test_ac_fol_7_to_flag_reaches_the_connector_and_success_message(run, dbp):
    runner = FakeRunner()
    code, out, _ = run("--db", dbp, "--today", TODAY, "followup", "Priya Nair", "--to", "p@example.com", runner=runner)
    assert code == 0 and len(runner.calls) == 1
    assert payload(runner.calls[0][1])["to"] == "p@example.com"
    assert re.fullmatch(r"Draft created for Priya Nair \(\d+ items: \d+ overdue, \d+ open\)\. Draft id: r-123\n", out)


def test_fr_fol_validation_errors(run, dbp):
    code, _, err = run("--db", dbp, "followup", "Priya Nair", "--to", "not-an-email")
    assert code == 2 and "invalid email address" in err
    code, _, err = run("--db", dbp, "followup", "--all", "--to", "a@b.com")
    assert code == 2 and "--to cannot be used with --all" in err
    code, _, err = run("--db", dbp, "followup", "Dave")
    assert code == 1 and err.strip() == 'error: no person named "Dave"'


def test_ac_fol_6_gml_7_all_dry_run_lists_each_person_once_with_shared_items(run, dbp, fixture_items):
    code, out, err = run("--db", dbp, "--today", TODAY, "followup", "--all", "--dry-run")
    assert code == 0
    greetings = re.findall(r"^Hi (\w+),$", out, flags=re.M)
    expected = {name for _, name in fu.people_with_items(fixture_items, D)}
    assert len(greetings) == len(expected) and "Anita" in greetings and greetings.count("Rahul") == 2
    shared = [b for b in blocks(out) if "gree on the component API" in b]
    assert len(shared) == 2
    assert any(b.find("Hi Anita,") >= 0 and "Shared with: Rahul Mehta" in b for b in shared)
    assert any("Hi Rahul," in b and "Shared with: Anita Desai" in b for b in shared)
    assert re.search(r"\d+ items have an ambiguous owner and were not included in any draft\.", err)


def test_ac_gml_8_all_continues_after_one_failure(run, dbp):
    class Flaky(FakeRunner):
        def __call__(self, argv, stdin, timeout):
            self.calls.append((argv, stdin, timeout))
            if "Hi Lena," in stdin:
                return RunResult(1, "", "boom")
            return RunResult(0, json.dumps({"result": "DRAFT_ID: ok", "is_error": False}))

    runner = Flaky()
    code, out, err = run("--db", dbp, "--today", TODAY, "followup", "--all", runner=runner)
    assert code == 1
    conn = db.connect(dbp, create=False)
    names = [n for _, n in fu.people_with_items(repo.fetch_items(conn), D)]
    conn.close()
    assert len(runner.calls) == len(names)                         # every person attempted
    assert f"Created {len(names) - 1} drafts, 1 failed (Lena Fischer)." in out
    assert "Subject: Follow-up" in out and "Hi Lena," in out        # failed draft text preserved
    assert err.count("error: could not create Gmail draft") == 1


def test_all_without_dry_run_creates_one_draft_per_person_with_no_recipient(run, dbp):
    runner = FakeRunner()
    code, out, _ = run("--db", dbp, "--today", TODAY, "followup", "--all", runner=runner)
    assert code == 0 and re.search(r"Created \d+ drafts\.", out)
    assert all("to" not in payload(c[1]) for c in runner.calls)


def test_pure_selection_rules(fixture_items):
    karan = next(o.person_id for i in fixture_items for o in i.owners if o.person_name == "Karan Joshi")
    sel = fu.select_items(fixture_items, karan, D)
    assert all(i.status == "open" and i.superseded_by is None for i in sel)
    flags = [i.due_date is not None and i.due_date < D for i in sel]
    assert flags == sorted(flags, reverse=True)                      # overdue first
    assert find(fixture_items, "2026-10-14", "final contract") in sel
