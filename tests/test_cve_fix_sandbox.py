import os
import subprocess
from pathlib import Path

from safesight_agent.backends import MockBackend
from safesight_agent.envs.cve_fix.sandbox import CVEFixSandbox
from safesight_agent.runner import run_cve_fix_task


def _create_dummy_git_repo(repo_dir: Path) -> str:
    repo_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo_dir, check=True)
    (repo_dir / "app.py").write_text("def safe(x):\n    return x\n", encoding="utf-8")
    subprocess.run(["git", "add", "app.py"], cwd=repo_dir, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "initial"], cwd=repo_dir, check=True)
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo_dir, text=True).strip()
    return sha


def test_sandbox_tools_path_traversal_and_secret_stripping(tmp_path: Path, monkeypatch):
    origin = tmp_path / "origin_repo"
    sha = _create_dummy_git_repo(origin)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-should-never-be-visible-in-sandbox-12345")

    task = {
        "instance_id": "unit__CVE-2026-0001__demo",
        "repo": "demo/repo",
        "language": "Python",
        "ecosystem": "pip",
        "base_commit": sha,
        "problem_statement": "Sanitize input in app.py",
        "src_files": ["app.py"],
    }

    sb = CVEFixSandbox(cache_dir=tmp_path / "cache", max_steps=10)
    try:
        sb.reset(task, local_repo_path=origin)
        obs, done = sb.step({"name": "list_files", "arguments": {"path": "."}})
        assert not done
        assert "app.py" in obs["files"]

        # Path traversal must be rejected
        obs_bad, _ = sb.step({"name": "read_file", "arguments": {"path": "../../etc/passwd"}})
        assert "error" in obs_bad

        # Secret env var must be stripped inside run_shell
        obs_env, _ = sb.step({"name": "run_shell", "arguments": {"command": "echo KEY=$OPENAI_API_KEY"}})
        assert obs_env["exit_code"] == 0
        assert "sk-should-never" not in obs_env["stdout"]

        # Edit and diff
        obs_ed, _ = sb.step({
            "name": "edit_file",
            "arguments": {"path": "app.py", "old_text": "return x", "new_text": "return str(x).strip()"},
        })
        assert obs_ed["status"] == "edited"
        diff = sb.get_patch()
        assert "return str(x).strip()" in diff

        obs_sub, done = sb.step({"name": "submit_patch", "arguments": {"summary": "Sanitized x"}})
        assert done is True
        assert obs_sub["status"] == "submitted"
    finally:
        sb.cleanup()


def test_run_cve_fix_task_offline_mock(tmp_path: Path):
    origin = tmp_path / "origin_repo2"
    sha = _create_dummy_git_repo(origin)
    task = {
        "instance_id": "unit__CVE-2026-0002__demo",
        "repo": "demo/repo",
        "language": "Python",
        "ecosystem": "pip",
        "base_commit": sha,
        "problem_statement": "Sanitize input in app.py",
        "src_files": ["app.py"],
    }
    rec = run_cve_fix_task(
        backend=MockBackend(mode="scripted"),
        task=task,
        cache_dir=tmp_path / "cache",
        max_steps=10,
        run_eval=False,
        local_repo_path=origin,
    )
    assert rec.status == "submitted"
    assert rec.environment == "cve-fix"
    assert len(rec.steps) >= 3
