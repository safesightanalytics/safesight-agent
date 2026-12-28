"""Regression: a blob-filtered bare cache must still yield a complete checkout.

Older versions cached repositories with `git clone --bare --filter=blob:none`.
The sandbox and evaluator clone that cache locally, and a local clone does not
lazily fetch missing blobs, so the working tree came out with its source files
missing. The README gold quickstart then reported resolved=False on every task.
"""
import subprocess
from pathlib import Path

from safesight_agent.envs.cve_fix.harness import ensure_bare_repo
from safesight_agent.envs.cve_fix.sandbox import CVEFixSandbox


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


def _partial_cache(tmp_path: Path):
    origin = tmp_path / "origin"
    origin.mkdir()
    _git(origin, "init", "-q", "-b", "main")
    _git(origin, "config", "user.email", "test@example.com")
    _git(origin, "config", "user.name", "Test")
    _git(origin, "config", "uploadpack.allowFilter", "true")
    (origin / "app.py").write_text("def safe(x):\n    return x\n", encoding="utf-8")
    (origin / "README.md").write_text("demo\n", encoding="utf-8")
    _git(origin, "add", ".")
    _git(origin, "commit", "-q", "-m", "initial")
    sha = _git(origin, "rev-parse", "HEAD")

    cache = tmp_path / "cache"
    cache.mkdir()
    bare = cache / "demo__repo.git"
    _git(tmp_path, "clone", "-q", "--bare", "--filter=blob:none", origin.as_uri(), str(bare))
    missing = _git(bare, "rev-list", "--objects", "--missing=print", sha)
    assert any(line.startswith("?") for line in missing.splitlines()), "fixture should be a partial clone"
    return cache, bare, sha


def test_partial_cache_is_filled_before_checkout(tmp_path: Path):
    cache, bare, sha = _partial_cache(tmp_path)
    ensure_bare_repo("demo/repo", sha, cache)
    missing = _git(bare, "rev-list", "--objects", "--missing=print", sha)
    assert not any(line.startswith("?") for line in missing.splitlines())

    task = {
        "instance_id": "unit__partial",
        "repo": "demo/repo",
        "language": "Python",
        "ecosystem": "pip",
        "base_commit": sha,
        "problem_statement": "demo",
        "src_files": ["app.py"],
    }
    sb = CVEFixSandbox(cache_dir=cache)
    try:
        sb.reset(task)
        obs, _ = sb.step({"name": "list_files", "arguments": {"path": ".", "max_depth": 2}})
        assert "app.py" in obs["files"]
        assert "README.md" in obs["files"]
        obs, _ = sb.step({"name": "read_file", "arguments": {"path": "app.py"}})
        assert "error" not in obs
        assert "return x" in obs["content"]
    finally:
        sb.cleanup()
