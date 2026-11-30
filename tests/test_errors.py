"""Spec 06: every row of the error-handling tables (AC-ERR-4/5) plus FR-PAR-4/5 skip rules."""
from __future__ import annotations

import pytest

from actiontrack import cli, ingest as ingest_mod
from actiontrack.models import ParsedNote, Skip
from actiontrack.parsing import parse_note
from conftest import write_notes


def test_fr_par_5_dated_note_without_items_is_recorded_undated_one_is_skipped(run, tmp_path):
    assert parse_note("x.md", b"# Meeting: T\nDate: 2026-09-01\n\nJust prose.\n").items == []
    assert parse_note("x.md", b"Just prose, no date, no items.\n") == Skip("no action items and no meeting date")
    folder = write_notes(tmp_path / "n", {"a.md": "just prose\n", "2026-09-01-b.md": "# Meeting: T\nDate: 2026-09-01\n"})
    code, out, err = run("--db", tmp_path / "a.db", "ingest", folder)
    assert code == 0 and "Ingested 1 file, skipped 1. 0 action items." in out
    assert "skip: a.md: no action items and no meeting date" in err


def test_ac_err_internal_error_in_one_file_is_a_skip_not_a_crash(run, tmp_path, monkeypatch):
    folder = write_notes(tmp_path / "n", {
        "2026-09-01-a.md": "# Meeting: T\nDate: 2026-09-01\nAttendees: Sam Okafor\n\n- [ ] Sam to do a\n",
        "2026-09-02-b.md": "# Meeting: T\nDate: 2026-09-02\nAttendees: Sam Okafor\n\n- [ ] Sam to do b\n"})
    real = ingest_mod.parse_note

    def flaky(name, raw):
        if name.endswith("a.md"):
            raise ValueError("boom")
        return real(name, raw)

    monkeypatch.setattr(ingest_mod, "parse_note", flaky)
    code, out, err = run("--db", tmp_path / "a.db", "ingest", folder)
    assert code == 0 and "Ingested 1 file, skipped 1. 1 action items." in out
    assert "skip: 2026-09-01-a.md: internal error: ValueError: boom" in err


def test_ac_err_5_unexpected_exception_becomes_error_exit_1(run, tmp_path, monkeypatch):
    folder = write_notes(tmp_path / "n", {"2026-09-01-a.md": "# Meeting: T\nDate: 2026-09-01\n\n- [ ] Sam to do a\n"})
    db_path = tmp_path / "a.db"
    run("--db", db_path, "ingest", folder)
    monkeypatch.setattr(cli, "cmd_list", lambda *a, **k: 1 / 0)
    code, _, err = run("--db", db_path, "list")
    assert code == 1 and err.startswith("error: unexpected failure: ZeroDivisionError")
    monkeypatch.setenv("ACTIONTRACK_DEBUG", "1")
    with pytest.raises(ZeroDivisionError):
        run("--db", db_path, "list")


def test_db_errors_exit_1(run, tmp_path):
    folder = write_notes(tmp_path / "n", {"2026-09-01-a.md": "# Meeting: T\nDate: 2026-09-01\n\n- [ ] Sam to do a\n"})
    code, _, err = run("--db", tmp_path / "no-such-dir" / "a.db", "ingest", folder)
    assert code == 1 and err.startswith("error: cannot open database")
    garbage = tmp_path / "garbage.db"
    garbage.write_bytes(b"this is not a sqlite database at all" * 10)
    for cmd in (("list",), ("ingest", folder)):
        code, _, err = run("--db", garbage, *cmd)
        assert code == 1 and err.startswith("error:"), cmd
    assert garbage.read_bytes().startswith(b"this is not")        # never clobbered


def test_non_database_sqlite_file_rejected_for_read_commands(run, tmp_path):
    import sqlite3
    other = tmp_path / "other.db"
    conn = sqlite3.connect(other); conn.execute("CREATE TABLE x(a)"); conn.commit(); conn.close()
    code, _, err = run("--db", other, "list")
    assert code == 1 and "is not an actiontrack database" in err


def test_usage_errors_exit_2(run, tmp_path):
    assert run()[0] == 2                                           # no command
    assert run("frobnicate")[0] == 2
    assert run("--today", "tomorrow", "list")[0] == 2
    assert run("ingest")[0] == 2


def test_warning_formats(run, tmp_path):
    folder = write_notes(tmp_path / "n", {
        "2026-09-01-a.md": ("# Meeting: T\nDate: 2026-09-01\nAttendees: Sam Okafor\n\n"
                            "- [ ] Write the docs\n- [ ] Dave to fix it\n- [ ] Sam to finish by 31 Nov\n"
                            "- [ ]\n- [ ] Sam to plan by mid-October\n"),
        "2026-09-02-b.md": "# Meeting: T\nDate: 2026-09-09\nAttendees: Sam Okafor\n\n- [ ] Sam to x\n",
    })
    code, _, err = run("--db", tmp_path / "a.db", "ingest", folder)
    lines = err.splitlines()
    assert code == 0
    assert "warn: 2026-09-01-a.md:5: no owner found" in lines
    assert 'warn: 2026-09-01-a.md:6: unknown owner "Dave"' in lines
    assert 'warn: 2026-09-01-a.md:7: due "31 Nov" not resolved' in lines
    assert "warn: 2026-09-01-a.md:8: empty action item" in lines
    assert 'warn: 2026-09-01-a.md:9: due "mid-October" not resolved' in lines
    assert "warn: 2026-09-02-b.md: Date 2026-09-09 differs from filename date 2026-09-02; using Date" in lines


def test_version_flag(run):
    from actiontrack import __version__
    code, out, _ = run("--version")
    assert code == 0 and out.strip() == f"actiontrack {__version__}"
