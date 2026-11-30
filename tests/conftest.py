from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from actiontrack import db, ingest as ingest_mod
from actiontrack import repository as repo
from actiontrack.cli import main

ROOT = Path(__file__).resolve().parent.parent
NOTES = ROOT / "notes"  # real sample notes: read-only fixture, never modified


@pytest.fixture(scope="session")
def notes_dir() -> Path:
    return NOTES


@pytest.fixture(scope="session")
def fixture_db_path(tmp_path_factory) -> Path:
    """The real notes/ ingested once; tests must treat it as read-only (copy it to modify)."""
    path = tmp_path_factory.mktemp("fixture") / "fixture.db"
    conn = db.connect(path, create=True)
    ingest_mod.ingest_folder(conn, NOTES)
    conn.close()
    return path


@pytest.fixture(scope="session")
def fixture_items(fixture_db_path):
    conn = db.connect(fixture_db_path, create=False)
    items = repo.fetch_items(conn)
    conn.close()
    return items


@pytest.fixture
def db_copy(fixture_db_path, tmp_path) -> Path:
    dst = tmp_path / "copy.db"
    shutil.copy(fixture_db_path, dst)
    return dst


@pytest.fixture
def run(capsys):
    """run(*args, runner=None) -> (exit_code, stdout, stderr)."""
    def _run(*args, runner=None):
        capsys.readouterr()
        code = main([str(a) for a in args], runner=runner)
        out, err = capsys.readouterr()
        return code, out, err
    return _run


def find(items, file_part: str, text_part: str):
    """The single item from a file whose task or raw text contains text_part."""
    hits = [i for i in items if file_part in i.file_name and text_part.lower() in i.raw_text.lower()]
    assert len(hits) == 1, f"{file_part!r}/{text_part!r}: {len(hits)} hits"
    return hits[0]


def write_notes(folder: Path, files: dict[str, str | bytes]) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        data = content if isinstance(content, bytes) else content.encode("utf-8")
        (folder / name).write_bytes(data)
    return folder
