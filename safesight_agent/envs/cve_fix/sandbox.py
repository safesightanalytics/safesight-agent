"""Sandboxed repository checkout and coding tool loop for CVE-Fix tasks."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .harness import ensure_bare_repo, run_cmd, sanitized_env
from .tools import CVE_FIX_SCHEMAS_OPENAI

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache"}


class CVEFixSandbox:
    """Isolated local git workspace for a single CVE-Fix coding task."""

    def __init__(
        self,
        cache_dir: Path | str,
        max_steps: int = 20,
        max_obs_chars: int = 4000,
        keep_workdir: bool = False,
    ) -> None:
        self.cache_dir = Path(cache_dir)
        self.max_steps = max_steps
        self.max_obs_chars = max_obs_chars
        self.keep_workdir = keep_workdir
        self.workdir: Optional[Path] = None
        self.repo_dir: Optional[Path] = None
        self.current_task: Optional[Dict[str, Any]] = None
        self.step_count: int = 0
        self.done: bool = False
        self.submitted_summary: str = ""

    def reset(self, task: Dict[str, Any], local_repo_path: Optional[Path | str] = None) -> Dict[str, Any]:
        """Checkout the vulnerable base_commit into a fresh temporary directory."""
        self.cleanup()
        self.current_task = task
        self.step_count = 0
        self.done = False
        self.submitted_summary = ""

        self.workdir = Path(tempfile.mkdtemp(prefix="ss_agent_"))
        self.repo_dir = self.workdir / "repo"

        if local_repo_path is not None:
            # Used in offline unit tests with a local git fixture
            rc, _, err = run_cmd(["git", "clone", "-q", str(local_repo_path), str(self.repo_dir)], cwd=self.workdir, timeout=60)
            if rc != 0:
                raise RuntimeError(f"local clone failed: {err}")
            if task.get("base_commit"):
                rc, _, err = run_cmd(["git", "checkout", "-q", "--detach", task["base_commit"]], cwd=self.repo_dir, timeout=60)
                if rc != 0:
                    raise RuntimeError(f"checkout failed: {err}")
        else:
            bare = ensure_bare_repo(task["repo"], task["base_commit"], self.cache_dir)
            rc, _, err = run_cmd(
                ["git", "clone", "-q", "--no-checkout", str(bare), str(self.repo_dir)],
                cwd=self.workdir,
                timeout=300,
            )
            if rc != 0:
                raise RuntimeError(f"clone failed: {err[-300:]}")
            rc, _, err = run_cmd(
                ["git", "checkout", "-q", "--detach", task["base_commit"]],
                cwd=self.repo_dir,
                timeout=120,
            )
            if rc != 0:
                raise RuntimeError(f"checkout failed: {err[-300:]}")

        return {
            "task_id": task["instance_id"],
            "repo": task.get("repo", ""),
            "language": task.get("language", ""),
            "ecosystem": task.get("ecosystem", ""),
            "prompt": task["problem_statement"],
            "max_steps": self.max_steps,
            "tool_schemas": CVE_FIX_SCHEMAS_OPENAI,
        }

    def _safe_path(self, rel_path: str) -> Path:
        assert self.repo_dir is not None
        base = self.repo_dir.resolve()
        target = (base / rel_path).resolve()
        if target != base and base not in target.parents:
            raise ValueError(f"Path escapes sandbox repository: {rel_path!r}")
        return target

    def _truncate(self, text: str) -> str:
        if len(text) <= self.max_obs_chars:
            return text
        return text[: self.max_obs_chars - 18] + "... [truncated]"

    def _tool_list_files(self, args: Dict[str, Any]) -> Dict[str, Any]:
        rel = str(args.get("path") or ".")
        max_depth = max(1, min(int(args.get("max_depth") or 3), 6))
        target = self._safe_path(rel)
        if not target.exists():
            return {"error": f"Path not found: {rel}"}
        assert self.repo_dir is not None
        base = self.repo_dir.resolve()
        files: List[str] = []
        base_depth = len(target.parts)
        for root, dirs, fnames in os.walk(target):
            cur = Path(root)
            depth = len(cur.parts) - base_depth
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
            if depth >= max_depth:
                dirs[:] = []
            for fn in sorted(fnames):
                files.append(str((cur / fn).relative_to(base)))
                if len(files) >= 300:
                    return {"files": files, "truncated": True}
        return {"files": files, "truncated": False}

    def _tool_read_file(self, args: Dict[str, Any]) -> Dict[str, Any]:
        rel = str(args.get("path") or "")
        if not rel:
            return {"error": "path is required"}
        target = self._safe_path(rel)
        if not target.is_file():
            return {"error": f"File not found: {rel}"}
        start = max(1, int(args.get("start_line") or 1))
        end = max(start, int(args.get("end_line") or (start + 199)))
        lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
        chunk = lines[start - 1 : end]
        numbered = [f"{i}: {line}" for i, line in enumerate(chunk, start=start)]
        return {
            "path": rel,
            "total_lines": len(lines),
            "start_line": start,
            "end_line": min(end, len(lines)),
            "content": self._truncate("\n".join(numbered)),
        }

    def _tool_search_code(self, args: Dict[str, Any]) -> Dict[str, Any]:
        query = str(args.get("query") or "")
        if not query:
            return {"error": "query is required"}
        rel = str(args.get("path") or ".")
        max_results = max(1, min(int(args.get("max_results") or 30), 100))
        target = self._safe_path(rel)
        assert self.repo_dir is not None
        rc, out, err = run_cmd(
            ["git", "grep", "-n", "-I", "--max-count", "10", query, "--", str(target.relative_to(self.repo_dir.resolve()))],
            cwd=self.repo_dir,
            timeout=30,
        )
        matches = [line for line in out.splitlines() if line.strip()][:max_results]
        if rc not in (0, 1) and not matches:
            return {"error": err[-400:] or "search failed", "matches": []}
        return {"matches": matches, "count": len(matches)}

    def _tool_edit_file(self, args: Dict[str, Any]) -> Dict[str, Any]:
        rel = str(args.get("path") or "")
        old_text = str(args.get("old_text") or "")
        new_text = str(args.get("new_text") or "")
        if not rel:
            return {"error": "path is required"}
        target = self._safe_path(rel)
        if old_text == "":
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(new_text, encoding="utf-8")
            return {"status": "written", "path": rel, "bytes": len(new_text.encode("utf-8"))}
        if not target.is_file():
            return {"error": f"File not found: {rel}"}
        content = target.read_text(encoding="utf-8", errors="replace")
        count = content.count(old_text)
        if count == 0:
            return {"error": f"old_text not found in {rel}"}
        if count > 1:
            return {"error": f"old_text matched {count} times in {rel}; provide more surrounding context"}
        updated = content.replace(old_text, new_text, 1)
        target.write_text(updated, encoding="utf-8")
        return {"status": "edited", "path": rel}

    def _tool_run_shell(self, args: Dict[str, Any]) -> Dict[str, Any]:
        command = str(args.get("command") or "")
        if not command.strip():
            return {"error": "command is required"}
        timeout = max(5, min(int(args.get("timeout") or 60), 180))
        assert self.repo_dir is not None
        try:
            res = subprocess.run(
                ["bash", "-lc", command],
                cwd=str(self.repo_dir),
                env=sanitized_env(),
                capture_output=True,
                text=True,
                timeout=timeout,
                errors="replace",
            )
            return {
                "exit_code": res.returncode,
                "stdout": self._truncate(res.stdout),
                "stderr": self._truncate(res.stderr),
            }
        except subprocess.TimeoutExpired:
            return {"exit_code": -1, "stdout": "", "stderr": f"TIMEOUT after {timeout}s"}

    def get_patch(self) -> str:
        """Capture current unified git diff of modified tracked files."""
        if self.repo_dir is None or not self.repo_dir.exists():
            return ""
        rc, out, _ = run_cmd(["git", "diff", "--no-color"], cwd=self.repo_dir, timeout=30)
        return out if rc == 0 else ""

    def step(self, tool_call: Dict[str, Any]) -> Tuple[Dict[str, Any], bool]:
        if self.current_task is None or self.repo_dir is None:
            raise RuntimeError("Call reset(task) before step().")
        if self.done:
            raise RuntimeError("Episode already finished.")

        name = str(tool_call.get("name") or "")
        args = tool_call.get("arguments") or {}

        if name == "submit_patch":
            self.submitted_summary = str(args.get("summary") or "")
            self.done = True
            patch = self.get_patch()
            return {"status": "submitted", "patch_bytes": len(patch.encode("utf-8"))}, True

        self.step_count += 1
        try:
            if name == "list_files":
                obs = self._tool_list_files(args)
            elif name == "read_file":
                obs = self._tool_read_file(args)
            elif name == "search_code":
                obs = self._tool_search_code(args)
            elif name == "edit_file":
                obs = self._tool_edit_file(args)
            elif name == "run_shell":
                obs = self._tool_run_shell(args)
            elif name == "git_diff":
                obs = {"diff": self._truncate(self.get_patch())}
            else:
                obs = {"error": f"Unknown tool: {name}"}
        except Exception as exc:
            obs = {"error": str(exc)}

        if self.step_count >= self.max_steps:
            self.done = True
            return {"observation": obs, "warning": "max_steps_reached"}, True
        return obs, False

    def cleanup(self) -> None:
        if self.workdir is not None and not self.keep_workdir:
            shutil.rmtree(self.workdir, ignore_errors=True)
        self.workdir = None
        self.repo_dir = None
