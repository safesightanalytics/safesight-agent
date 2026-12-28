"""Structural checks for the Harbor-format Fresh Bug-Fix sample (offline)."""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "environments" / "harbor" / "fresh-bugfix-sample"

if not ROOT.is_dir():  # source checkout only; the pip package does not ship environments/
    pytest.skip("Harbor sample not present", allow_module_level=True)


def task_dirs():
    return sorted(p for p in ROOT.iterdir() if (p / "task.toml").exists())


def test_sample_present():
    assert len(task_dirs()) == 10


def test_each_task_has_harbor_files():
    for d in task_dirs():
        for rel in ["instruction.md", "task.toml", "environment/Dockerfile", "solution/solve.sh",
                    "solution/gold.patch", "tests/test.sh", "tests/grade.py", "tests/test.patch", "tests/task.json"]:
            assert (d / rel).is_file(), f"{d.name} missing {rel}"
        cfg = (d / "task.toml").read_text()
        assert 'schema_version = "1.4"' in cfg
        assert re.search(r'^name = "safesightanalytics/', cfg, re.M)
        assert 'network_mode = "no-network"' in cfg
        assert 'workdir = "/repo"' in cfg
        meta = json.loads((d / "tests" / "task.json").read_text())
        assert meta["instance_id"] == d.name
        assert meta["FAIL_TO_PASS"], d.name
        docker = (d / "environment" / "Dockerfile").read_text()
        assert meta["base_commit"] in docker
        assert "git gc --prune=now" in docker, "future history must be pruned"


def test_manifest_lists_every_task():
    manifest = (ROOT / "dataset.toml").read_text()
    assert 'name = "safesightanalytics/fresh-bugfix-sample"' in manifest
    names = set(re.findall(r'^name = "(safesightanalytics/[^"]+)"$', manifest, re.M)) - {"safesightanalytics/fresh-bugfix-sample"}
    expected = {re.search(r'^name = "([^"]+)"', (d / "task.toml").read_text(), re.M).group(1) for d in task_dirs()}
    assert names == expected
    assert len(re.findall(r'^digest = "sha256:[a-f0-9]{64}"$', manifest, re.M)) == 10


def test_no_private_answer_dirs():
    names = {p.name for p in ROOT.rglob("*")}
    assert "PRIVATE_eval_answers" not in names
    assert "PRIVATE_test_answers" not in names
