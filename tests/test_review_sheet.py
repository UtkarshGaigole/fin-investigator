"""eval/check_set2.py must not overwrite a review sheet that has hand ticks."""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "eval"), str(ROOT / "train")]
import check_set2  # noqa: E402


def test_review_sheet_with_ticks_is_not_overwritten(tmp_path, monkeypatch):
    monkeypatch.setattr(check_set2, "ROOT", tmp_path)
    (tmp_path / "eval").mkdir()
    sheet = tmp_path / "eval" / "review_set2.md"
    sheet.write_text("## q26\n- [x] checked\n", encoding="utf-8")
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE documents (accession TEXT, source_path TEXT, source_url TEXT)")
    with pytest.raises(FileExistsError):
        check_set2.write_review(conn, [], 2)
    assert "[x]" in sheet.read_text(encoding="utf-8")          # ticks kept
    check_set2.write_review(conn, [], 2, force=True)           # explicit overwrite still possible
    assert "[x]" not in sheet.read_text(encoding="utf-8")
    sheet.write_text("- [ ] checked\n", encoding="utf-8")
    check_set2.write_review(conn, [], 2)                       # no ticks yet: regenerating is fine
