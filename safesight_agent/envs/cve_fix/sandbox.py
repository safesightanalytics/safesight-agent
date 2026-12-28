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

EDIT_TOOL_NAMES = {"edit_file", "str_replace", "replace_in_file"}
WRITE_TOOL_NAMES = {"write_file", "create_file"}


def _bwrap_available() -> bool:
    if not shutil.which("bwrap"):
        return False
    try:
        res = subprocess.run(
            ["bwrap", "--ro-bind", "/", "/", "--unshare-all", "--die-with-parent", "true"],
            capture_output=True,
            timeout=15,
        )
        return res.returncode == 0
    except Exception:
        return False


class CVEFixSandbox:
    """Isolated local git workspace for a single CVE-Fix coding task.

    Isolation (on by default):
    - After checkout, every ref other than HEAD is deleted and unreachable objects are
      pruned, so commits made after base_commit (including the merged fix) cannot be
      read with git log --all, git show <sha> or similar.
    - run_shell executes inside a bubblewrap sandbox when available: only system
      directories, toolchain caches (read-only) and the repository checkout are visible,
      and there is no network. Host paths such as the harness, datasets or answer files
      are not visible to the agent. Set isolate_shell=False or the environment
      variable SAFESIGHT_SHELL_ISOLATION=0 to disable this.
    """

    def __init__(
        self,
        cache_dir: Path | str,
        max_steps: int = 20,
        max_obs_chars: int = 4000,
        keep_workdir: bool = False,
        isolate_shell: Optional[bool] = None,
        prune_future_history: bool = True,
    ) -> None:
        self.cache_dir = Path(cache_dir)
        self.max_steps = max_steps
        self.max_obs_chars = max_obs_chars
        self.keep_workdir = keep_workdir
        if isolate_shell is None:
            isolate_shell = os.environ.get("SAFESIGHT_SHELL_ISOLATION", "1") != "0"
        self.isolate_shell = bool(isolate_shell)
        self.prune_future_history = prune_future_history
        self.workdir: Optional[Path] = None
        self.repo_dir: Optional[Path] = None
        self.current_task: Optional[Dict[str, Any]] = None
        self.step_count: int = 0
        self.done: bool = False
        self.submitted_summary: str = ""
        self.history_pruned: bool = False
        self.shell_isolated: bool = False

    def reset(self, task: Dict[str, Any], local_repo_path: Optional[Path | str] = None) -> Dict[str, Any]:
        """Checkout the vulnerable base_commit into a fresh temporary directory."""
        self.cleanup()
        self.current_task = task
        self.step_count = 0
        self.done = False
        self.submitted_summary = ""
        self.history_pruned = False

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

        if self.prune_future_history:
            self._prune_future_history()

        self.shell_isolated = self.isolate_shell and _bwrap_available()

        return {
            "task_id": task["instance_id"],
            "repo": task.get("repo", ""),
            "language": task.get("language", ""),
            "ecosystem": task.get("ecosystem", ""),
            "prompt": task["problem_statement"],
            "max_steps": self.max_steps,
            "tool_schemas": CVE_FIX_SCHEMAS_OPENAI,
        }

    def _prune_future_history(self) -> None:
        """Drop every ref except HEAD and prune unreachable objects (later commits)."""
        assert self.repo_dir is not None
        _, out, _ = run_cmd(["git", "remote"], cwd=self.repo_dir, timeout=30)
        for remote in [r.strip() for r in out.splitlines() if r.strip()]:
            run_cmd(["git", "remote", "remove", remote], cwd=self.repo_dir, timeout=30)
        _, out, _ = run_cmd(["git", "for-each-ref", "--format=%(refname)"], cwd=self.repo_dir, timeout=30)
        for ref in [r.strip() for r in out.splitlines() if r.strip()]:
            run_cmd(["git", "update-ref", "-d", ref], cwd=self.repo_dir, timeout=30)
        run_cmd(["git", "reflog", "expire", "--expire=now", "--all"], cwd=self.repo_dir, timeout=60)
        rc, _, _ = run_cmd(["git", "gc", "--prune=now", "--quiet"], cwd=self.repo_dir, timeout=300)
        self.history_pruned = rc == 0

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
        query = str(args.get("query") or args.get("pattern") or "")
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

    @staticmethod
    def _strip_line_numbers(text: str) -> str:
        """Remove 'N: ' prefixes if every non-empty line carries one (copied from read_file output)."""
        lines = text.split("\n")
        body = [ln for ln in lines if ln.strip()]
        if body and all(re.match(r"^\s*\d+: ", ln) for ln in body):
            return "\n".join(re.sub(r"^(\s*)\d+: ", r"\1", ln) if ln.strip() else ln for ln in lines)
        return text

    def _tool_edit_file(self, args: Dict[str, Any]) -> Dict[str, Any]:
        rel = str(args.get("path") or args.get("file_path") or "")
        old_text = args.get("old_text")
        if old_text is None:
            old_text = args.get("old_str", "")
        new_text = args.get("new_text")
        if new_text is None:
            new_text = args.get("new_str", "")
        old_text = "" if old_text is None else str(old_text)
        new_text = "" if new_text is None else str(new_text)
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
        note = ""
        if count == 0:
            stripped = self._strip_line_numbers(old_text)
            if stripped != old_text and content.count(stripped) >= 1:
                old_text = stripped
                new_text = self._strip_line_numbers(new_text)
                count = content.count(old_text)
                note = "(line-number prefixes copied from read_file output were ignored)"
        if count == 0 and "\r\n" in content and "\r\n" not in old_text:
            crlf_old = old_text.replace("\n", "\r\n")
            if content.count(crlf_old) == 1:
                old_text = crlf_old
                new_text = new_text.replace("\n", "\r\n")
                count = 1
        if count == 0:
            return {
                "error": f"old_text not found in {rel}. Copy the exact existing text (without the 'N: ' line numbers shown by read_file), including indentation.",
            }
        if count > 1:
            return {"error": f"old_text matched {count} times in {rel}; provide more surrounding context"}
        updated = content.replace(old_text, new_text, 1)
        target.write_text(updated, encoding="utf-8")
        rc, diff, _ = run_cmd(["git", "diff", "--no-color", "--", rel], cwd=self.repo_dir, timeout=30)
        res: Dict[str, Any] = {"status": "edited", "path": rel}
        if note:
            res["note"] = note
        if rc == 0:
            res["diff_after_edit"] = self._truncate(diff)
        return res

    def _tool_write_file(self, args: Dict[str, Any]) -> Dict[str, Any]:
        rel = str(args.get("path") or args.get("file_path") or "")
        content = args.get("content")
        if content is None:
            content = args.get("new_text", args.get("text"))
        if not rel:
            return {"error": "path is required"}
        if content is None:
            return {"error": "content is required"}
        target = self._safe_path(rel)
        assert self.repo_dir is not None
        if ".git" in target.relative_to(self.repo_dir.resolve()).parts:
            return {"error": "cannot write inside .git"}
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(str(content), encoding="utf-8")
        return {"status": "written", "path": rel, "bytes": len(str(content).encode("utf-8"))}

    def _shell_env(self) -> Dict[str, str]:
        home = Path.home()
        extra = {
            "GOPROXY": "off",
            "GOFLAGS": "-mod=mod",
            "GOTOOLCHAIN": "local",
            "GOSUMDB": "off",
            "GOMODCACHE": str(home / "go" / "pkg" / "mod"),
            "GOCACHE": str(self.workdir / "gocache") if self.workdir else str(home / ".cache" / "go-build"),
            "npm_config_offline": "true",
            "npm_config_cache": str(home / ".npm"),
            "PIP_NO_INDEX": "1",
            "UV_OFFLINE": "1",
            "GIT_TERMINAL_PROMPT": "0",
            "HOME": str(self.workdir / "home") if self.workdir else "/tmp",
            "COREPACK_ENABLE_DOWNLOAD_PROMPT": "0",
        }
        if self.workdir:
            (self.workdir / "home").mkdir(exist_ok=True)
            (self.workdir / "gocache").mkdir(exist_ok=True)
        env = sanitized_env(extra)
        keep_prefixes = ("PATH", "LANG", "LC_", "TERM", "TZ")
        env = {k: v for k, v in env.items() if k.startswith(keep_prefixes) or k in extra}
        return env

    def _bwrap_command(self, command: str) -> List[str]:
        assert self.repo_dir is not None and self.workdir is not None
        home = Path.home()
        repo = str(self.repo_dir.resolve())
        cmd = ["bwrap", "--die-with-parent", "--unshare-all", "--new-session"]
        for p in ("/usr", "/bin", "/lib", "/lib64", "/etc", "/opt"):
            if Path(p).exists():
                cmd += ["--ro-bind", p, p]
        cmd += ["--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--dir", "/home", "--dir", str(home)]
        for cache in (home / "go" / "pkg" / "mod", home / ".cache" / "go-build", home / ".npm", home / ".cache" / "uv"):
            if cache.exists():
                cmd += ["--ro-bind", str(cache), str(cache)]
        for d in (self.workdir / "home", self.workdir / "gocache"):
            cmd += ["--bind", str(d), str(d)]
        cmd += ["--bind", repo, "/repo"]
        cmd += ["--chdir", "/repo", "--", "bash", "-c", command]
        return cmd

    def _tool_run_shell(self, args: Dict[str, Any]) -> Dict[str, Any]:
        command = str(args.get("command") or args.get("cmd") or "")
        if not command.strip():
            return {"error": "command is required"}
        timeout = max(5, min(int(args.get("timeout") or 60), 180))
        assert self.repo_dir is not None
        env = self._shell_env()
        if self.shell_isolated:
            argv = self._bwrap_command(command)
        else:
            argv = ["bash", "-c", command]
        try:
            res = subprocess.run(
                argv,
                cwd=str(self.repo_dir),
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout,
                errors="replace",
            )
            return {
                "exit_code": res.returncode,
                "stdout": self._truncate(res.stdout.replace("/repo/", "")),
                "stderr": self._truncate(res.stderr.replace("/repo/", "")),
            }
        except subprocess.TimeoutExpired:
            return {"exit_code": -1, "stdout": "", "stderr": f"TIMEOUT after {timeout}s"}

    def get_patch(self) -> str:
        """Capture the current unified git diff, including new untracked files."""
        if self.repo_dir is None or not self.repo_dir.exists():
            return ""
        # Intent-to-add makes new files show up in 'git diff' without staging content.
        run_cmd(["git", "add", "-N", "--", "."], cwd=self.repo_dir, timeout=30)
        rc, out, _ = run_cmd(["git", "diff", "--no-color"], cwd=self.repo_dir, timeout=30)
        return out if rc == 0 else ""

    def step(self, tool_call: Dict[str, Any]) -> Tuple[Dict[str, Any], bool]:
        if self.current_task is None or self.repo_dir is None:
            raise RuntimeError("Call reset(task) before step().")
        if self.done:
            raise RuntimeError("Episode already finished.")

        name = str(tool_call.get("name") or "")
        args = tool_call.get("arguments") or {}
        if not isinstance(args, dict):
            args = {}

        if name in ("submit_patch", "submit"):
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
            elif name in EDIT_TOOL_NAMES:
                obs = self._tool_edit_file(args)
            elif name in WRITE_TOOL_NAMES:
                obs = self._tool_write_file(args)
            elif name == "run_shell":
                obs = self._tool_run_shell(args)
            elif name == "git_diff":
                obs = {"diff": self._truncate(self.get_patch()) or "(no changes yet)"}
            else:
                obs = {"error": f"Unknown tool: {name}. Available tools: list_files, search_code, read_file, edit_file, str_replace, write_file, run_shell, git_diff, submit_patch."}
        except Exception as exc:
            obs = {"error": str(exc)}

        # The step budget is enforced per model turn by the runner, not per tool call,
        # so a turn with several parallel tool calls counts as one step.
        return obs, False

    def cleanup(self) -> None:
        if self.workdir is not None and not self.keep_workdir:
            shutil.rmtree(self.workdir, ignore_errors=True)
        self.workdir = None
        self.repo_dir = None
