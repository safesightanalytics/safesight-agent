"""Local evaluation harness for SafeSight CVE-Fix Tasks.

Checks out the vulnerable base_commit from a local bare-repo cache (cloning on demand),
installs dependencies, applies the model patch + test patch, runs the ecosystem test runner,
and reports whether all FAIL_TO_PASS and PASS_TO_PASS tests pass.
"""
from __future__ import annotations

import concurrent.futures as cf
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

SENSITIVE_ENV_PATTERNS = (
    "API_KEY", "SECRET", "TOKEN", "PASSWORD", "CREDENTIAL", "PRIVATE_KEY", "AUTH"
)


def sanitized_env(extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """Build a subprocess environment with common secret variables stripped."""
    env: Dict[str, str] = {}
    for k, v in os.environ.items():
        ku = k.upper()
        if any(pat in ku for pat in SENSITIVE_ENV_PATTERNS):
            continue
        env[k] = v
    env.setdefault("COREPACK_ENABLE_DOWNLOAD_PROMPT", "0")
    if extra:
        env.update(extra)
    return env


def run_cmd(
    cmd: List[str],
    cwd: Path | str,
    env: Optional[Dict[str, str]] = None,
    timeout: int = 300,
) -> Tuple[int, str, str]:
    full_env = sanitized_env(env)
    try:
        res = subprocess.run(
            cmd,
            cwd=str(cwd),
            env=full_env,
            capture_output=True,
            text=True,
            timeout=timeout,
            errors="replace",
        )
        return res.returncode, res.stdout, res.stderr
    except subprocess.TimeoutExpired:
        return -1, "", f"TIMEOUT after {timeout}s"
    except FileNotFoundError as exc:
        return -2, "", str(exc)


def load_cve_fix_tasks(path: Path | str) -> Dict[str, Dict[str, Any]]:
    tasks: Dict[str, Dict[str, Any]] = {}
    with Path(path).open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                t = json.loads(line)
                tasks[t["instance_id"]] = t
    return tasks


def _missing_objects(bare: Path, commit: str) -> List[str]:
    """Object ids reachable from commit that are absent locally (partial clone)."""
    rc, out, _ = run_cmd(
        ["git", "rev-list", "--objects", "--missing=print", f"{commit}^{{commit}}"],
        cwd=bare,
        timeout=120,
    )
    if rc != 0:
        return []
    return [line[1:] for line in out.splitlines() if line.startswith("?")]


def _fill_missing_blobs(bare: Path, base_commit: str) -> None:
    """Download file contents that a blob-filtered (partial) cache does not have.

    The sandbox and the evaluator clone this bare cache locally. A local clone of a
    partial clone does not lazily fetch missing blobs, so a checkout would silently
    produce a working tree with the source files missing.
    """
    if not _missing_objects(bare, base_commit):
        return
    # Preferred: refetch every object from origin without a blob filter.
    run_cmd(
        [
            "git", "-c", "fetch.negotiationAlgorithm=noop", "fetch", "-q", "--refetch", "--no-filter", "origin",
            "+refs/heads/*:refs/heads/*", "+refs/tags/*:refs/tags/*",
        ],
        cwd=bare,
        timeout=600,
    )
    missing = _missing_objects(bare, base_commit)
    if missing:
        # Fallback: ask the promisor remote for exactly the missing objects.
        try:
            subprocess.run(
                ["git", "cat-file", "--batch-check=%(objectname)"],
                cwd=str(bare),
                input="\n".join(missing) + "\n",
                env=sanitized_env(),
                capture_output=True,
                text=True,
                timeout=600,
            )
        except Exception:
            pass
        missing = _missing_objects(bare, base_commit)
    if missing:
        raise RuntimeError(
            f"cached repository {bare.name} is missing {len(missing)} objects for {base_commit[:12]} "
            "and they could not be downloaded; delete the cached repository and retry"
        )


def ensure_bare_repo(repo: str, base_commit: str, cache_dir: Path | str) -> Path:
    cdir = Path(cache_dir)
    cdir.mkdir(parents=True, exist_ok=True)
    bare = cdir / (repo.replace("/", "__") + ".git")
    if not bare.exists():
        # Full clone (no --filter=blob:none): later local clones of this cache need the blobs.
        rc, _, err = run_cmd(
            ["git", "clone", "--bare", f"https://github.com/{repo}.git", str(bare)],
            cwd=cdir,
            timeout=600,
        )
        if rc != 0:
            shutil.rmtree(bare, ignore_errors=True)
            raise RuntimeError(f"git clone failed for {repo}: {err[-300:]}")
    rc, _, _ = run_cmd(["git", "cat-file", "-e", f"{base_commit}^{{commit}}"], cwd=bare, timeout=30)
    if rc != 0:
        run_cmd(["git", "fetch", "origin", base_commit], cwd=bare, timeout=120)
    # Repair caches created by older versions, which cloned with --filter=blob:none.
    _fill_missing_blobs(bare, base_commit)
    return bare


def apply_patch(workdir: Path | str, text: str, name: str = "model") -> Tuple[bool, str]:
    if not text or not text.strip():
        return True, ""
    p = Path(workdir) / f".safesight_{name}.patch"
    p.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")
    rc, out, err = run_cmd(["git", "apply", "--whitespace=nowarn", str(p)], cwd=workdir, timeout=60)
    if rc != 0:
        rc, out, err = run_cmd(["git", "apply", "--whitespace=nowarn", "--3way", str(p)], cwd=workdir, timeout=60)
    if rc != 0:
        rc2, out2, err2 = run_cmd(["patch", "--batch", "--forward", "-p1", "-i", str(p)], cwd=workdir, timeout=60)
        if rc2 == 0:
            rc, err = 0, ""
        else:
            err = (err or "") + (err2 or out2 or "")
    p.unlink(missing_ok=True)
    return rc == 0, err


def parse_go_test_json(stdout: str) -> Tuple[Set[str], Set[str]]:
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

    def leaves(s: Set[str]) -> Set[str]:
        return {t for t in s if not any(o.startswith(t + "/") for o in s)}

    return leaves(passed), leaves(failed)


def parse_pytest_output(stdout: str) -> Tuple[Set[str], Set[str]]:
    passed, failed = set(), set()
    pat = re.compile(r"^([^\s]+::[^\s]+)\s+(PASSED|FAILED|ERROR|XFAIL|XPASS)", re.M)
    for m in pat.finditer(stdout):
        node, status = m.group(1), m.group(2)
        if status == "PASSED":
            passed.add(node)
        elif status in ("FAILED", "ERROR"):
            failed.add(node)
    return passed, failed


def _json_from(out: str, marker: str) -> Optional[Dict[str, Any]]:
    idx = out.find(marker)
    if idx == -1:
        idx = out.find("{")
    if idx == -1:
        return None
    try:
        return json.loads(out[idx:])
    except Exception:
        try:
            return json.JSONDecoder().raw_decode(out[idx:])[0]
        except Exception:
            return None


def parse_js_json(out: str, workdir: Path | str, runner: str) -> Tuple[Set[str], Set[str]]:
    passed, failed = set(), set()
    if runner in ("vitest", "jest"):
        marker = '{"numTotalTestSuites"' if runner == "vitest" else '{"numFailedTestSuites"'
        data = _json_from(out, marker)
        if not data:
            return passed, failed
        for tr in data.get("testResults", []):
            fname = os.path.relpath(tr.get("name", ""), str(workdir))
            for a in tr.get("assertionResults", []):
                tid = f"{fname}::{a.get('fullName') or a.get('title')}"
                if a.get("status") == "passed":
                    passed.add(tid)
                elif a.get("status") == "failed":
                    failed.add(tid)
    elif runner == "mocha":
        data = _json_from(out, "{")
        if not data:
            return passed, failed
        passed = {t.get("fullTitle") or t.get("title") for t in data.get("passes", [])}
        failed = {t.get("fullTitle") or t.get("title") for t in data.get("failures", [])}
    return passed, failed


def setup_task_env(task: Dict[str, Any], workdir: Path | str, timeout: int = 300) -> Tuple[bool, str, Dict[str, str]]:
    eco = task["ecosystem"]
    if eco == "go":
        return True, "", {"GOFLAGS": "-mod=readonly", "CGO_ENABLED": "0"}
    if eco == "pip":
        venv = Path(workdir) / ".venv"
        if shutil.which("uv"):
            rc, _, err = run_cmd(["uv", "venv", "-q", str(venv)], cwd=workdir, timeout=120)
            if rc != 0:
                return False, f"venv_failed: {err[-200:]}", {}
            py = str(venv / "bin" / "python")
            rc, _, err = run_cmd(
                ["uv", "pip", "install", "-q", "--python", py, "pytest", "pytest-asyncio", "pytest-mock"],
                cwd=workdir,
                timeout=timeout,
            )
            if rc != 0:
                return False, f"pytest_install_failed: {err[-200:]}", {}
            specs = [task.get("install_spec") or "."] + [".[test]", ".[tests]", ".[dev]", "."]
            last = ""
            for spec in dict.fromkeys(specs):
                rc, _, err = run_cmd(["uv", "pip", "install", "-q", "--python", py, "-e", spec], cwd=workdir, timeout=timeout)
                if rc == 0:
                    return True, "", {}
                last = err
            return False, f"pip_install_failed: {last[-200:]}", {}
        # Fallback to stdlib venv + pip
        import sys as _sys
        rc, _, err = run_cmd([_sys.executable, "-m", "venv", str(venv)], cwd=workdir, timeout=120)
        if rc != 0:
            return False, f"venv_failed: {err[-200:]}", {}
        pip_bin = str(venv / "bin" / "pip")
        rc, _, err = run_cmd([pip_bin, "install", "-q", "pytest", "pytest-asyncio", "pytest-mock"], cwd=workdir, timeout=timeout)
        if rc != 0:
            return False, f"pytest_install_failed: {err[-200:]}", {}
        specs = [task.get("install_spec") or "."] + [".[test]", ".[tests]", ".[dev]", "."]
        last = ""
        for spec in dict.fromkeys(specs):
            rc, _, err = run_cmd([pip_bin, "install", "-q", "-e", spec], cwd=workdir, timeout=timeout)
            if rc == 0:
                return True, "", {}
            last = err
        return False, f"pip_install_failed: {last[-200:]}", {}

    # npm / pnpm
    if task.get("package_manager") == "pnpm":
        cmd = ["pnpm", "install", "--no-frozen-lockfile"]
    else:
        cmd = ["npm", "install", "--no-audit", "--no-fund"]
    rc, out, err = run_cmd(cmd, cwd=workdir, timeout=timeout)
    if rc != 0:
        return False, f"npm_install_failed: {(err or out)[-200:]}", {}
    return True, "", {}


def run_task_tests(
    task: Dict[str, Any],
    workdir: Path | str,
    env: Dict[str, str],
    timeout: int = 300,
) -> Tuple[int, Set[str], Set[str], str]:
    eco = task["ecosystem"]
    if eco == "go":
        cmd = ["go", "test", "-v", "-json", "-count=1", "-timeout=90s"] + list(task["test_packages"])
        rc, out, err = run_cmd(cmd, cwd=workdir, env=env, timeout=timeout)
        p, f = parse_go_test_json(out)
    elif eco == "pip":
        pytest_bin = str(Path(workdir) / ".venv" / "bin" / "pytest")
        files = [x for x in task["test_files"] if x.endswith(".py") and os.path.basename(x) != "conftest.py"]
        cmd = [pytest_bin, "-v", "--tb=short", "--no-header", "-o", "addopts="] + files
        rc, out, err = run_cmd(cmd, cwd=workdir, timeout=timeout)
        p, f = parse_pytest_output(out)
    else:
        files = [x for x in task["test_files"] if x.endswith((".js", ".ts", ".mjs", ".cjs", ".jsx", ".tsx"))]
        runner = task["test_runner"]
        cmd = {
            "vitest": ["npx", "vitest", "run", "--reporter=json"],
            "jest": ["npx", "jest", "--json", "--runInBand"],
            "mocha": ["npx", "mocha", "--reporter", "json"],
        }[runner] + files
        rc, out, err = run_cmd(cmd, cwd=workdir, timeout=timeout)
        p, f = parse_js_json(out, workdir, runner)
    return rc, p, f, (out or "")[-1500:] + (err or "")[-1500:]


def evaluate_patch(
    task: Dict[str, Any],
    model_patch: str,
    cache_dir: Path | str,
    timeout: int = 300,
    keep_workdir: bool = False,
) -> Dict[str, Any]:
    """Evaluate a single CVE-Fix patch in a clean temporary checkout."""
    iid = task["instance_id"]
    res: Dict[str, Any] = {
        "instance_id": iid,
        "language": task.get("language", ""),
        "split": task.get("split", ""),
        "resolved": False,
        "status": "",
        "f2p_passed": 0,
        "f2p_total": len(task.get("FAIL_TO_PASS") or []),
        "p2p_passed": 0,
        "p2p_total": len(task.get("PASS_TO_PASS") or []),
    }
    t0 = time.time()
    workdir = Path(tempfile.mkdtemp(prefix="ss_eval_"))
    try:
        bare = ensure_bare_repo(task["repo"], task["base_commit"], cache_dir)
        repo_dir = workdir / "repo"
        rc, _, err = run_cmd(["git", "clone", "-q", "--no-checkout", str(bare), str(repo_dir)], cwd=workdir, timeout=300)
        if rc != 0:
            res["status"] = f"clone_failed: {err[-200:]}"
            return res
        rc, _, err = run_cmd(["git", "checkout", "-q", "--detach", task["base_commit"]], cwd=repo_dir, timeout=120)
        if rc != 0:
            res["status"] = f"checkout_failed: {err[-200:]}"
            return res
        ok, why, env = setup_task_env(task, repo_dir, timeout)
        if not ok:
            res["status"] = why
            return res
        ok, err = apply_patch(repo_dir, model_patch, "model")
        if not ok:
            res["status"] = f"model_patch_apply_failed: {err[-300:]}"
            return res
        ok, err = apply_patch(repo_dir, task["test_patch"], "test")
        if not ok:
            res["status"] = f"test_patch_apply_failed: {err[-300:]}"
            return res
        rc, passed, failed, tail = run_task_tests(task, repo_dir, env, timeout)
        f2p, p2p = set(task["FAIL_TO_PASS"]), set(task["PASS_TO_PASS"])
        res["f2p_passed"] = len(f2p & passed)
        res["p2p_passed"] = len(p2p & passed)
        res["test_rc"] = rc
        resolved = f2p <= passed and p2p <= passed and not (f2p & failed) and not (p2p & failed)
        res["resolved"] = bool(resolved)
        if resolved:
            res["status"] = "resolved"
        else:
            res["status"] = "not_resolved"
            res["f2p_not_passed"] = sorted(f2p - passed)[:20]
            res["p2p_not_passed"] = sorted(p2p - passed)[:20]
            if not passed and not failed:
                res["status"] = "tests_did_not_run"
                res["log_tail"] = tail[-800:]
        return res
    except Exception as exc:
        res["status"] = f"error: {exc}"
        return res
    finally:
        res["duration_sec"] = round(time.time() - t0, 1)
        if keep_workdir:
            res["workdir"] = str(workdir)
        else:
            shutil.rmtree(workdir, ignore_errors=True)


def evaluate_predictions(
    tasks: Dict[str, Dict[str, Any]],
    predictions: Dict[str, str],
    cache_dir: Path | str,
    workers: int = 2,
    timeout: int = 300,
    keep_workdirs: bool = False,
) -> Dict[str, Any]:
    """Evaluate a mapping of {instance_id: model_patch} in parallel."""
    results: List[Dict[str, Any]] = []
    with cf.ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        futs = {}
        for iid, patch in predictions.items():
            if iid not in tasks:
                results.append({"instance_id": iid, "resolved": False, "status": "unknown_instance"})
                continue
            futs[ex.submit(evaluate_patch, tasks[iid], patch, cache_dir, timeout, keep_workdirs)] = iid
        for fut in cf.as_completed(futs):
            results.append(fut.result())

    results.sort(key=lambda r: r["instance_id"])
    n = len(results)
    resolved = sum(1 for r in results if r.get("resolved"))
    by_lang: Dict[str, Dict[str, int]] = {}
    for r in results:
        b = by_lang.setdefault(r.get("language", "?"), {"tasks": 0, "resolved": 0})
        b["tasks"] += 1
        b["resolved"] += int(bool(r.get("resolved")))
    return {
        "tasks_evaluated": n,
        "resolved": resolved,
        "resolved_rate": round(resolved / n, 4) if n else 0.0,
        "by_language": by_lang,
        "results": results,
    }
