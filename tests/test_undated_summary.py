"""Spec 03 FR-PAR-11b: wording of the undated-file WARNING block, including the singular forms."""
from conftest import write_notes


def test_undated_block_singular_and_plural_wording(run, tmp_path):
    folder = write_notes(tmp_path / "n", {"undated.md": "- [ ] Sam to chase the vendor by 2026-11-02\n"})
    code, _, err = run("--db", tmp_path / "a.db", "ingest", folder)
    lines = err.splitlines()
    assert code == 0
    assert "Extracted 1 action item." in lines
    assert "- 1 item has a valid due date." in lines
    assert "- 0 items have unknown due dates." in lines

    folder = write_notes(tmp_path / "m", {"undated.md": "- [ ] Sam to chase the vendor\n- [ ] Sam to call by 2026-11-02\n"})
    _, _, err = run("--db", tmp_path / "b.db", "ingest", folder)
    assert "- 1 item has an unknown due date." in err.splitlines()
