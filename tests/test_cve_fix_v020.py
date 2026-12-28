import json
import subprocess
from pathlib import Path

from safesight_agent.backends.base import AssistantTurn, LLMBackend, ToolCallRequest
from safesight_agent.envs.cve_fix.sandbox import CVEFixSandbox
from safesight_agent.runner import run_cve_fix_task


def _repo_with_future_commit(repo_dir: Path):
    repo_dir.mkdir(parents=True, exist_ok=True)
    g = lambda *a: subprocess.run(["git", *a], cwd=repo_dir, check=True, capture_output=True, text=True)
    g("init", "-q", "-b", "main")
    g("config", "user.email", "test@example.com")
    g("config", "user.name", "Test")
    (repo_dir / "app.py").write_text("def safe(x):\n    return x\n", encoding="utf-8")
    g("add", "app.py")
    g("commit", "-q", "-m", "initial")
    base = g("rev-parse", "HEAD").stdout.strip()
    (repo_dir / "app.py").write_text("def safe(x):\n    return str(x).strip()  # FUTURE_FIX\n", encoding="utf-8")
    g("commit", "-q", "-am", "future fix")
    future = g("rev-parse", "HEAD").stdout.strip()
    return base, future


def _task(sha):
    return {
        "instance_id": "unit__demo",
        "repo": "demo/repo",
        "language": "Python",
        "ecosystem": "pip",
        "base_commit": sha,
        "problem_statement": "Sanitize input in app.py",
        "src_files": ["app.py"],
    }


def test_future_commits_are_not_visible(tmp_path: Path):
    origin = tmp_path / "origin"
    base, future = _repo_with_future_commit(origin)
    sb = CVEFixSandbox(cache_dir=tmp_path / "cache")
    try:
        sb.reset(_task(base), local_repo_path=origin)
        obs, _ = sb.step({"name": "run_shell", "arguments": {"command": f"git show {future}"}})
        assert "FUTURE_FIX" not in json.dumps(obs)
        obs, _ = sb.step({"name": "run_shell", "arguments": {"command": "git log --all -p"}})
        assert "FUTURE_FIX" not in json.dumps(obs)
    finally:
        sb.cleanup()


def test_edit_aliases_and_untracked_files_in_patch(tmp_path: Path):
    origin = tmp_path / "origin2"
    base, _ = _repo_with_future_commit(origin)
    sb = CVEFixSandbox(cache_dir=tmp_path / "cache")
    try:
        sb.reset(_task(base), local_repo_path=origin)
        obs, done = sb.step({"name": "str_replace", "arguments": {"path": "app.py", "old_str": "return x", "new_str": "return x + 1"}})
        assert obs["status"] == "edited" and not done
        obs, _ = sb.step({"name": "write_file", "arguments": {"path": "extra.py", "content": "VALUE = 1\n"}})
        assert obs["status"] == "written"
        patch = sb.get_patch()
        assert "return x + 1" in patch
        assert "extra.py" in patch
        # More tool calls than max_steps do not end the episode; the runner owns the turn budget.
        for _ in range(25):
            _, done = sb.step({"name": "git_diff", "arguments": {}})
            assert not done
    finally:
        sb.cleanup()


class _ScriptedBackend(LLMBackend):
    provider_name = "scripted"

    def __init__(self, turns):
        super().__init__(model="scripted", timeout=10)
        self.turns = list(turns)
        self.seen_results = []

    def start_conversation(self, system_prompt, user_prompt, tool_schemas, task=None):
        self.system_prompt = system_prompt
        self.user_prompt = user_prompt
        return {"i": 0}

    def next_turn(self, state):
        i = state["i"]
        state["i"] += 1
        if i < len(self.turns):
            return self.turns[i]
        return AssistantTurn(text="", tool_calls=[ToolCallRequest(id=f"c{i}", name="read_file", arguments={"path": "app.py"})])

    def append_tool_results(self, state, results):
        self.seen_results.extend(results)


def test_budget_warning_and_autosubmit_at_step_limit(tmp_path: Path):
    origin = tmp_path / "origin3"
    base, _ = _repo_with_future_commit(origin)
    turns = [
        AssistantTurn(text="", tool_calls=[ToolCallRequest(id="a", name="read_file", arguments={"path": "app.py"})]),
        AssistantTurn(text="", tool_calls=[ToolCallRequest(id="b", name="edit_file", arguments={"path": "app.py", "old_text": "return x", "new_text": "return x * 2"})]),
    ]
    backend = _ScriptedBackend(turns)
    rec = run_cve_fix_task(backend=backend, task=_task(base), cache_dir=tmp_path / "cache", max_steps=4, local_repo_path=origin)
    assert rec.status == "max_steps"
    assert "return x * 2" in (rec.final_output or "")
    assert len(rec.steps) == 4
    budgets = [r["output"].get("step_budget") for r in backend.seen_results if isinstance(r["output"], dict)]
    assert budgets and budgets[0]["step_limit"] == 4
    assert any(b and "warning" in b for b in budgets)
    assert "Step limit: 4" in backend.user_prompt
