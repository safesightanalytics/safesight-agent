"""Checks for the static Fresh Bug-Fix Index under docs/ (offline)."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"

if not (DOCS / "index.html").is_file():  # source checkout only
    pytest.skip("Index site not present", allow_module_level=True)


def test_index_files_exist():
    for rel in ["index.html", "assets/style.css", "assets/app.js", "assets/safesight-logo.png",
                "data/leaderboard.json", "data/sources/fresh-bugfix-leaderboard.csv"]:
        assert (DOCS / rel).is_file(), rel


def test_generated_json_is_up_to_date():
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_index_data.py"), "--check"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_json_rows_are_consistent_and_public():
    data = json.loads((DOCS / "data" / "leaderboard.json").read_text())
    assert data["slices"], "no slices"
    text = json.dumps(data)
    assert "PRIVATE_" not in text
    for sl in data["slices"]:
        assert re.fullmatch(r"\d{4}-\d{2}", sl["month"])
        for e in sl["entries"]:
            if e["status"] == "scored":
                assert e["total"] and e["resolved"] is not None
                assert abs(100.0 * e["resolved"] / e["total"] - e["resolved_pct"]) < 0.06
            else:
                assert e["resolved_pct"] is None


def test_no_private_answers_or_personal_emails_in_site():
    files = [p for p in DOCS.rglob("*") if p.is_file() and p.suffix in {".html", ".css", ".js", ".json", ".csv"}]
    for p in files:
        t = p.read_text(encoding="utf-8")
        assert "PRIVATE_eval_answers" not in t and "PRIVATE_test_answers" not in t, p
        assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", t), f"email address in {p}"


def test_local_assets_referenced_by_index_exist():
    html = (DOCS / "index.html").read_text()
    for ref in re.findall(r'(?:href|src)="([^"#:]+)"', html):
        if ref.startswith("//"):
            continue
        assert (DOCS / ref).exists(), ref
