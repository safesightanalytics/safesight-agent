import json
import tarfile
from pathlib import Path

import pytest

from safesight_agent.schema import TrajectoryRecord, write_trajectories_jsonl
from safesight_agent.sharing.bundler import create_share_bundle


def _make_sample_file(tmp_path: Path) -> Path:
    rec = TrajectoryRecord(
        task_id="t_share_1",
        environment="research",
        provider="mock",
        model="mock-scripted",
        prompt="Test prompt with email test.user@example.com and /home/devuser/repo",
        status="submitted",
        final_output={"ok": True},
    )
    p = tmp_path / "run.jsonl"
    write_trajectories_jsonl(p, [rec])
    return p


def test_sharing_requires_explicit_consent(tmp_path: Path):
    inp = _make_sample_file(tmp_path)
    with pytest.raises(PermissionError):
        create_share_bundle(inp, tmp_path / "out", consent=False)


def test_sharing_declined_writes_nothing(tmp_path: Path):
    inp = _make_sample_file(tmp_path)
    out_dir = tmp_path / "out"
    res = create_share_bundle(inp, out_dir, consent=False, confirm_fn=lambda preview: False)
    assert res["shared"] is False
    assert not out_dir.exists()


def test_sharing_with_consent_creates_scrubbed_bundle(tmp_path: Path):
    inp = _make_sample_file(tmp_path)
    out_dir = tmp_path / "out"
    res = create_share_bundle(inp, out_dir, consent=True, contributor="tester")
    assert res["shared"] is True
    bundle = Path(res["bundle_path"])
    assert bundle.is_file()

    with tarfile.open(bundle, "r:gz") as tar:
        names = set(tar.getnames())
        assert {"trajectories_scrubbed.jsonl", "manifest.json", "HOW_TO_SUBMIT.txt"} <= names
        raw_jsonl = tar.extractfile("trajectories_scrubbed.jsonl").read().decode("utf-8")
        assert "test.user@example.com" not in raw_jsonl
        assert "/home/devuser" not in raw_jsonl
        assert "[REDACTED_EMAIL]" in raw_jsonl
        manifest = json.loads(tar.extractfile("manifest.json").read().decode("utf-8"))
        assert manifest["record_count"] == 1
        assert manifest["contributor"] == "tester"
