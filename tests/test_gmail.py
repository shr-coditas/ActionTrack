"""Spec 07 (AC-GML-*): drafts only, never sends. The real `claude` is never spawned."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from actiontrack import gmail
from actiontrack.gmail import DraftError, RunResult, create_draft

SRC = Path(__file__).resolve().parent.parent / "src" / "actiontrack"


class FakeRunner:
    def __init__(self, result=None, exc=None):
        self.result, self.exc, self.calls = result, exc, []

    def __call__(self, argv, stdin, timeout):
        self.calls.append((argv, stdin, timeout))
        if self.exc:
            raise self.exc
        return self.result or RunResult(0, json.dumps({"result": "DRAFT_ID: r-123", "is_error": False}))


def payload(stdin: str) -> dict:
    return json.loads(stdin[stdin.index("{"):])


def test_ac_gml_2_only_create_draft_is_allowed_and_send_tools_denied():
    runner = FakeRunner()
    assert create_draft(None, "Subject", "Body", runner) == "r-123"
    (argv, stdin, timeout), = runner.calls
    assert argv[:2] == ["claude", "-p"]
    assert argv[argv.index("--allowedTools") + 1] == "mcp__claude_ai_Gmail__create_draft"
    denied = argv[argv.index("--disallowedTools") + 1].split(",")
    assert {"mcp__claude_ai_Gmail__send_message", "mcp__claude_ai_Gmail__reply",
            "mcp__claude_ai_Gmail__forward"} <= set(denied)
    assert argv[argv.index("--tools") + 1] == ""                     # all built-in tools off
    assert argv.count("--allowedTools") == 1 and timeout == 120
    assert "Do NOT send" in stdin                                    # prompt instructs draft-only


def test_ac_gml_6_recipient_only_when_given():
    r1, r2 = FakeRunner(), FakeRunner()
    create_draft(None, "S", "B — body", r1)
    create_draft("a@b.com", "S", "B", r2)
    assert "to" not in payload(r1.calls[0][1])
    assert payload(r2.calls[0][1]) == {"to": "a@b.com", "subject": "S", "body": "B"}
    assert payload(r1.calls[0][1])["body"] == "B — body"        # data copied verbatim, unicode intact


@pytest.mark.parametrize("runner,message", [
    (FakeRunner(RunResult(1, "", "boom\nnot logged in")), "status 1: not logged in"),
    (FakeRunner(RunResult(0, json.dumps({"result": "nope", "is_error": True}))), "nope"),
    (FakeRunner(RunResult(0, json.dumps({"result": "done, no id", "is_error": False}))), "no draft id"),
    (FakeRunner(exc=FileNotFoundError("claude")), "claude CLI not found"),
    (FakeRunner(exc=subprocess.TimeoutExpired("claude", 120)), "timed out"),
    (FakeRunner(exc=PermissionError("denied")), "cannot run claude"),
])
def test_ac_gml_4_failures_raise_draft_error(runner, message):
    with pytest.raises(DraftError, match=re.escape(message)):
        create_draft(None, "S", "B", runner)


def test_draft_id_parsed_from_plain_text_output_too():
    assert create_draft(None, "S", "B", FakeRunner(RunResult(0, "ok\nDRAFT_ID: abc-9\n"))) == "abc-9"


def test_env_override_of_tool_name(monkeypatch):
    monkeypatch.setattr(gmail, "ALLOWED_TOOL", "mcp__other__create_draft")
    runner = FakeRunner()
    create_draft(None, "S", "B", runner)
    assert "mcp__other__create_draft" in runner.calls[0][0]


def test_ac_gml_5_no_send_capable_tool_outside_the_deny_list():
    pattern = re.compile(r"(send_message|__reply\b|__forward\b|messages\.send|\.send\()")
    offenders = []
    for path in SRC.glob("*.py"):
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if pattern.search(line):
                in_deny_list = path.name == "gmail.py" and line.strip().startswith('"mcp__claude_ai_Gmail__')
                if not in_deny_list:
                    offenders.append(f"{path.name}:{n}: {line.strip()}")
    assert offenders == []


def test_architecture_subprocess_only_in_gmail_and_pure_modules_have_no_io():
    for path in SRC.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        if path.name != "gmail.py":
            assert "import subprocess" not in text, path.name
    for name in ("dates", "parsing", "owners", "duplicates", "queries", "followup", "models", "errors"):
        text = (SRC / f"{name}.py").read_text(encoding="utf-8")
        for banned in ("import sqlite3", "import subprocess", "date.today(", "datetime.now(", "from . import repository",
                       "from .db", "from .gmail", "from .cli"):
            assert banned not in text, (name, banned)
    for path in SRC.glob("*.py"):
        if path.name not in ("db.py", "repository.py"):
            assert "import sqlite3" not in path.read_text(encoding="utf-8") or path.name in ("cli.py", "ingest.py"), path.name
