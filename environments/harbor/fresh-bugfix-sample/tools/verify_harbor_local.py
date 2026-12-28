#!/usr/bin/env python3
"""Oracle/nop check for Harbor-format SafeSight tasks without Docker.

For each task: clone the repo from a local bare cache, check out base_commit, prune
later history (as the Dockerfile does), install dependencies, then run the task's
verifier twice: once on the untouched checkout (nop, expect 0) and once after the
reference solution (oracle, expect 1).

Usage: python3 verify_harbor_local.py <harbor_tasks_dir> <bare_repo_cache> <report.json>
"""
import json, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path

tasks_dir, cache, report_path = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve()

def sh(cmd, cwd, env=None, timeout=600):
    e = os.environ.copy(); e["COREPACK_ENABLE_DOWNLOAD_PROMPT"] = "0"; e["CI"] = "true"; e["COREPACK_HOME"] = "/tmp/safesight_corepack"
    if env: e.update(env)
    r = subprocess.run(cmd, cwd=str(cwd), env=e, capture_output=True, text=True, timeout=timeout, errors="replace")
    return r.returncode, r.stdout, r.stderr

def prepare(task_dir, work):
    task = json.loads((task_dir / "tests" / "task.json").read_text())
    bare = cache / (task["repo"].replace("/", "__") + ".git")
    repo = work / "repo"
    assert sh(["git", "clone", "--quiet", str(bare), str(repo)], work)[0] == 0, "clone"
    assert sh(["git", "checkout", "--quiet", "--detach", task["base_commit"]], repo)[0] == 0, "checkout"
    for r in sh(["git", "remote"], repo)[1].split():
        sh(["git", "remote", "remove", r], repo)
    for b in sh(["git", "for-each-ref", "--format=%(refname)", "refs/heads", "refs/tags"], repo)[1].split():
        sh(["git", "update-ref", "-d", b], repo)
    sh(["git", "reflog", "expire", "--expire=now", "--all"], repo)
    sh(["git", "gc", "--prune=now", "--quiet"], repo)
    eco = task["ecosystem"]
    env = {}
    if eco == "go":
        sh(["go", "mod", "download"], repo, timeout=600)
    elif eco == "pip":
        venv = work / "venv"
        sh(["uv", "venv", "--python", "3.13", str(venv)], repo)
        vpy = str(venv / "bin" / "python")
        sh(["uv", "pip", "install", "--python", vpy, "pytest", "pytest-asyncio", "pytest-mock"], repo)
        for spec in [".[test]", ".[tests]", ".[dev]", "."]:
            if sh(["uv", "pip", "install", "--python", vpy, "-e", spec], repo)[0] == 0:
                break
        env["PATH"] = str(venv / "bin") + os.pathsep + os.environ["PATH"]
    else:
        pm = task.get("package_manager") or "npm"
        cmd = {"pnpm": ["pnpm", "install", "--no-frozen-lockfile"], "yarn": ["yarn", "install"]}.get(pm, ["npm", "install", "--no-audit", "--no-fund", "--legacy-peer-deps"])
        sh(cmd, repo, timeout=600)
    return task, repo, env

def grade(task_dir, repo, env, work, label):
    logs = work / f"logs_{label}"
    e = dict(env); e.update({"REPO_DIR": str(repo), "TESTS_DIR": str(task_dir / "tests"), "VERIFIER_DIR": str(logs)})
    sh(["bash", str(task_dir / "tests" / "test.sh")], repo, env=e, timeout=900)
    reward = (logs / "reward.txt").read_text().strip() if (logs / "reward.txt").exists() else None
    checks = json.loads((logs / "checks.json").read_text()) if (logs / "checks.json").exists() else {}
    return reward, checks

results = []
for task_dir in sorted(p for p in tasks_dir.iterdir() if (p / "task.toml").exists()):
    t0 = time.time()
    row = {"task": task_dir.name}
    for label in ("nop", "oracle"):
        work = Path(tempfile.mkdtemp(prefix="harbor_local_"))
        try:
            task, repo, env = prepare(task_dir, work)
            if label == "oracle":
                gp = task_dir / "solution" / "gold.patch"
                rc, _, err = sh(["git", "apply", "--whitespace=nowarn", str(gp)], repo)
                if rc != 0:
                    rc, _, err = sh(["patch", "--batch", "--forward", "-p1", "-i", str(gp)], repo)
                row["gold_applied"] = rc == 0
            reward, checks = grade(task_dir, repo, env, work, label)
            row[label] = reward
            row[label + "_checks"] = {k: v for k, v in checks.items() if k not in ("log_tail",)}
            if reward != ("0" if label == "nop" else "1"):
                row[label + "_log_tail"] = checks.get("log_tail", "")[-800:]
        finally:
            shutil.rmtree(work, ignore_errors=True)
    row["seconds"] = round(time.time() - t0, 1)
    row["ok"] = row.get("nop") == "0" and row.get("oracle") == "1"
    results.append(row)
    print(json.dumps({k: row[k] for k in ("task", "nop", "oracle", "ok", "seconds")}), flush=True)

summary = {"tasks": len(results), "ok": sum(r["ok"] for r in results),
           "nop_zero": sum(r.get("nop") == "0" for r in results), "oracle_one": sum(r.get("oracle") == "1" for r in results)}
report_path.write_text(json.dumps({"summary": summary, "results": results}, indent=2) + "\n")
print(json.dumps(summary))
