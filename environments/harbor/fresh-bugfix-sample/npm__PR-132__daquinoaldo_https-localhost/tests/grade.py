#!/usr/bin/env python3
"""Verifier for SafeSight Fresh Bug-Fix tasks in Harbor format.

Runs inside the task container after the agent stops (Harbor copies this folder to
/tests). It restores the task's test files, applies the task's test patch, runs the
tests, and writes 1 or 0 to /logs/verifier/reward.txt plus a per-check record in
/logs/verifier/checks.json.

Environment overrides (for running the verifier outside a container):
  REPO_DIR     repository checkout (default /repo)
  TESTS_DIR    folder holding task.json and test.patch (default /tests)
  VERIFIER_DIR where reward.txt and checks.json are written (default /logs/verifier)
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(os.environ.get("REPO_DIR", "/repo"))
TESTS = Path(os.environ.get("TESTS_DIR", "/tests"))
LOGS = Path(os.environ.get("VERIFIER_DIR", "/logs/verifier"))
TIMEOUT = int(os.environ.get("VERIFIER_TEST_TIMEOUT", "600"))


def run(cmd, cwd, env=None, timeout=TIMEOUT):
    e = os.environ.copy()
    e.setdefault("COREPACK_ENABLE_DOWNLOAD_PROMPT", "0")
    e.setdefault("CI", "true")
    if env:
        e.update(env)
    try:
        r = subprocess.run(cmd, cwd=str(cwd), env=e, capture_output=True, text=True,
                           timeout=timeout, errors="replace")
        return r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired:
        return -1, "", f"TIMEOUT after {timeout}s"
    except FileNotFoundError as ex:
        return -2, "", str(ex)


def apply_patch_file(path):
    rc, _, err = run(["git", "apply", "--whitespace=nowarn", str(path)], REPO, timeout=60)
    if rc != 0:
        rc, _, err = run(["git", "apply", "--whitespace=nowarn", "--3way", str(path)], REPO, timeout=60)
    if rc != 0:
        rc, _, err2 = run(["patch", "--batch", "--forward", "-p1", "-i", str(path)], REPO, timeout=60)
        err = err or err2
    return rc == 0, err


def patch_paths(text):
    paths = set()
    for line in text.splitlines():
        m = re.match(r"^diff --git a/(.*?) b/(.*)$", line)
        if m:
            paths.update([m.group(1), m.group(2)])
    return paths


def restore_test_files(task, test_patch):
    """Undo any agent edits to test files, then remove agent-added files under test dirs."""
    base = task["base_commit"]
    files = set(task.get("test_files") or []) | patch_paths(test_patch)
    for f in sorted(files):
        rc, _, _ = run(["git", "cat-file", "-e", f"{base}:{f}"], REPO, timeout=30)
        if rc == 0:
            run(["git", "checkout", base, "--", f], REPO, timeout=30)
        else:
            p = REPO / f
            if p.exists():
                p.unlink()


def parse_go(stdout):
    passed, failed = set(), set()
    for line in stdout.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except Exception:
            continue
        test, pkg, action = ev.get("Test"), ev.get("Package", ""), ev.get("Action")
        if not test:
            continue
        tid = f"{pkg}::{test}"
        if action == "pass":
            passed.add(tid)
        elif action == "fail":
            failed.add(tid)

    def leaves(s):
        return {t for t in s if not any(o.startswith(t + "/") for o in s)}
    return leaves(passed), leaves(failed)


def parse_pytest(stdout):
    passed, failed = set(), set()
    pat = re.compile(r"^(\S+::\S+)\s+(PASSED|FAILED|ERROR)\b")
    for line in stdout.splitlines():
        m = pat.match(line.strip())
        if m:
            (passed if m.group(2) == "PASSED" else failed).add(m.group(1))
    return passed, failed


def first_json(text):
    for i, ch in enumerate(text):
        if ch == "{":
            try:
                return json.loads(text[i:])
            except Exception:
                continue
    return None


def parse_vitest(stdout):
    passed, failed = set(), set()
    data = first_json(stdout)
    if not data:
        return passed, failed
    for tr in data.get("testResults", []):
        fname = tr.get("name", "")
        try:
            rel = Path(fname).resolve().relative_to(REPO.resolve()).as_posix()
        except Exception:
            rel = Path(fname).name
        for a in tr.get("assertionResults", []):
            title = a.get("fullName") or a.get("title") or ""
            ids = {f"{rel}::{title}", f"{Path(fname).name}::{title}"}
            if a.get("status") == "passed":
                passed |= ids
            elif a.get("status") == "failed":
                failed |= ids
    return passed, failed


def parse_tap(stdout):
    passed, failed = set(), set()
    for line in stdout.splitlines():
        m = re.match(r"^(ok|not ok)\s+\d+\s+-\s+(.+)$", line.strip())
        if m:
            name = re.sub(r"\s+#\s+(SKIP|TODO).*$", "", m.group(2)).strip()
            (passed if m.group(1) == "ok" else failed).add(name)
    return passed, failed


def eval_go(task):
    pkgs = task.get("test_packages") or ["."]
    rc, out, err = run(["go", "test", "-json", "-count=1", "-timeout=300s"] + pkgs, REPO)
    p, f = parse_go(out)
    return rc, p, f, out + "\n" + err


def eval_python(task):
    py = "python" if subprocess.run(["python", "-c", "import pytest"], capture_output=True).returncode == 0 else None
    if py is None:
        venv = Path(tempfile.mkdtemp()) / "venv"
        run(["uv", "venv", "--python", "3.13", str(venv)], REPO, timeout=120)
        vpy = str(venv / "bin" / "python")
        run(["uv", "pip", "install", "--python", vpy, "pytest", "pytest-asyncio", "pytest-mock"], REPO, timeout=180)
        for spec in [".[test]", ".[tests]", ".[dev]", "."]:
            if run(["uv", "pip", "install", "--python", vpy, "-e", spec], REPO, timeout=240)[0] == 0:
                break
        py = vpy
    tests = [f for f in task.get("test_files", []) if f.endswith(".py") and os.path.basename(f) != "conftest.py"]
    rc, out, err = run([py, "-m", "pytest", "-o", "addopts=", "-v", "--tb=short", "--no-header"] + tests,
                       REPO, env={"PYTHONPATH": str(REPO)})
    p, f = parse_pytest(out)
    return rc, p, f, out + "\n" + err


def eval_npm(task):
    runner = task.get("test_runner") or "vitest"
    tests = [f for f in task.get("test_files", []) if f.endswith((".js", ".ts", ".mjs", ".cjs", ".jsx", ".tsx"))]
    def bin_or_npx(name, args):
        local = REPO / "node_modules" / ".bin" / name
        return ([str(local)] + args) if local.exists() else (["npx", name] + args)
    if runner == "vitest":
        cmd, parser = bin_or_npx("vitest", ["run", "--reporter=json"] + tests), parse_vitest
    elif runner == "jest":
        cmd, parser = bin_or_npx("jest", ["--json", "--runInBand"] + tests), parse_vitest
    else:
        cmd, parser = ["node", "--test", "--test-reporter=tap"] + tests, parse_tap
    rc, out, err = run(cmd, REPO)
    p, f = parser(out)
    return rc, p, f, out + "\n" + err


def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    task = json.loads((TESTS / "task.json").read_text())
    test_patch = (TESTS / "test.patch").read_text()
    checks = {"instance_id": task["instance_id"]}
    reward = 0
    try:
        restore_test_files(task, test_patch)
        ok, err = apply_patch_file(TESTS / "test.patch")
        checks["test_patch_applied"] = ok
        if not ok:
            checks["error"] = "test patch did not apply: " + err[-300:]
        else:
            eco = task["ecosystem"]
            rc, passed, failed, log = {"go": eval_go, "pip": eval_python}.get(eco, eval_npm)(task)
            f2p, p2p = task["FAIL_TO_PASS"], task["PASS_TO_PASS"]
            f2p_missing = [t for t in f2p if t not in passed]
            p2p_missing = [t for t in p2p if t not in passed]
            checks.update({
                "exit_code": rc,
                "no_failing_tests": len(failed) == 0,
                "fail_to_pass_passed": len(f2p) - len(f2p_missing),
                "fail_to_pass_total": len(f2p),
                "pass_to_pass_passed": len(p2p) - len(p2p_missing),
                "pass_to_pass_total": len(p2p),
                "fail_to_pass_missing": f2p_missing[:10],
                "pass_to_pass_missing": p2p_missing[:10],
            })
            resolved = rc == 0 and not failed and not f2p_missing and not p2p_missing
            reward = 1 if resolved else 0
            if not resolved:
                checks["log_tail"] = log[-1500:]
    except Exception as ex:  # never leave the reward unwritten
        checks["error"] = f"{type(ex).__name__}: {ex}"
    checks["resolved"] = bool(reward)
    (LOGS / "reward.txt").write_text(f"{reward}\n")
    (LOGS / "checks.json").write_text(json.dumps(checks, indent=2) + "\n")
    print(json.dumps({k: v for k, v in checks.items() if k != "log_tail"}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
