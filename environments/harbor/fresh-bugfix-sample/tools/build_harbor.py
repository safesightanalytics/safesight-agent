#!/usr/bin/env python3
"""Build Harbor-format tasks from the public SafeSight Fresh Bug-Fix free sample.

Usage: python3 build_harbor.py <sample_dir> <out_dir>
Only the 10-task free sample (public, with gold and test patches) is used.
"""
import json, re, shutil, sys
from pathlib import Path

src = Path(sys.argv[1]); out = Path(sys.argv[2])
if out.exists():
    shutil.rmtree(out)
out.mkdir(parents=True)

rows = {}
for line in (src / "data" / "tasks.jsonl").read_text().splitlines():
    if line.strip():
        d = json.loads(line); rows[d["instance_id"]] = d

PRUNE = """RUN git checkout --quiet --detach {base} \\
 && for r in $(git remote); do git remote remove "$r"; done \\
 && for b in $(git for-each-ref --format='%(refname)' refs/heads refs/tags); do git update-ref -d "$b"; done \\
 && git reflog expire --expire=now --all \\
 && git gc --prune=now --quiet
"""

def dockerfile(meta, row):
    eco = row["ecosystem"]; repo = row["repo"]; base = row["base_commit"]
    clone = f"RUN git clone --quiet https://github.com/{repo}.git /repo\nWORKDIR /repo\n" + PRUNE.format(base=base)
    if eco == "go":
        return ("FROM golang:1.27-bookworm\n"
                "RUN apt-get update && apt-get install -y --no-install-recommends git patch python3 ca-certificates && rm -rf /var/lib/apt/lists/*\n"
                "ENV GOTOOLCHAIN=auto\n" + clone +
                "RUN go mod download all || go mod download || true\nRUN go test -count=0 ./... >/dev/null 2>&1 || true\n")
    if eco == "pip":
        return ("FROM python:3.13-slim\n"
                "RUN apt-get update && apt-get install -y --no-install-recommends git patch ca-certificates && rm -rf /var/lib/apt/lists/*\n"
                "RUN pip install --no-cache-dir uv\n" + clone +
                "RUN uv venv --python 3.13 /opt/venv \\\n && uv pip install --python /opt/venv/bin/python pytest pytest-asyncio pytest-mock \\\n && for spec in '.[test]' '.[tests]' '.[dev]' '.'; do uv pip install --python /opt/venv/bin/python -e \"$spec\" && break; done || true\n"
                "ENV PATH=/opt/venv/bin:$PATH\n")
    return ("FROM node:24-bookworm-slim\n"
            "RUN apt-get update && apt-get install -y --no-install-recommends git patch python3 ca-certificates && rm -rf /var/lib/apt/lists/*\n"
            "RUN corepack enable || true\n" + clone +
            "ENV COREPACK_ENABLE_DOWNLOAD_PROMPT=0 CI=true\n"
            f"RUN {'pnpm install --no-frozen-lockfile' if (row.get('package_manager') or 'npm') == 'pnpm' else ('yarn install' if row.get('package_manager') == 'yarn' else 'npm install --no-audit --no-fund --legacy-peer-deps')} || true\n")

def toml_str(s):
    return json.dumps(s)

SOLVE = """#!/bin/bash
# Reference solution: apply the upstream fix (gold patch) to /repo.
set -euo pipefail
cd /repo
git apply --whitespace=nowarn /solution/gold.patch || patch --batch --forward -p1 -i /solution/gold.patch
"""

TESTSH = """#!/bin/bash
# Harbor verifier entrypoint. Grades the agent's changes in /repo with the task's
# test patch and writes the reward to /logs/verifier/reward.txt (1 = resolved, 0 = not).
mkdir -p /logs/verifier
python3 /tests/grade.py
"""

names = []
for tdir in sorted((src / "tasks").iterdir()):
    iid = tdir.name
    row = rows[iid]
    meta = json.loads((tdir / "metadata.json").read_text())
    name = "safesightanalytics/" + re.sub(r"[^a-z0-9._-]", "-", iid.lower().replace("__", "-"))
    names.append(name)
    t = out / iid
    for sub in ("environment", "solution", "tests"):
        (t / sub).mkdir(parents=True)
    ps = (tdir / "problem_statement.md").read_text().rstrip() + "\n"
    instr = (ps + "\n## Instructions\n\n"
             f"- The repository `{row['repo']}` is checked out at the base commit `{row['base_commit']}` in `/repo`.\n"
             "- Edit the source code in `/repo` so the issue above is fixed.\n"
             "- Do not modify test files. The grader restores test files and then applies its own tests, so edits to tests do not help.\n"
             "- Your changes are graded automatically after you finish. Leave your edits in the working tree; you do not need to commit.\n"
             "- There is no network access.\n")
    (t / "instruction.md").write_text(instr)
    docker = dockerfile(meta, row)
    if iid == "npm__PR-132__daquinoaldo_https-localhost":
        # Pre-generate localhost certificates while the build still has network.
        # The verifier runs with no network, and this package otherwise downloads mkcert.
        docker += ("\n# Pre-generate localhost certificates while the build still has network.\n"
                   "# The verifier runs with no network, and this package otherwise downloads mkcert.\n"
                   "RUN node --experimental-strip-types -e 'import { getCerts } from \"./src/certs.ts\"; await getCerts()'\n")
        # Harbor's no-network egress sidecar has IPv4 but no IPv6, so Node clients
        # resolve "localhost" to 127.0.0.1 while the server binds it to ::1.
        docker += ("\n# Harbor runs no-network tasks behind an egress sidecar that has an IPv4 address\n"
                   "# but no IPv6 address. With Node's default verbatim DNS order this server binds\n"
                   "# \"localhost\" to ::1, while clients that resolve \"localhost\" with AI_ADDRCONFIG\n"
                   "# get only 127.0.0.1 and fail with ECONNREFUSED. Prefer IPv4 so both agree.\n"
                   "ENV NODE_OPTIONS=--dns-result-order=ipv4first\n")
    (t / "environment" / "Dockerfile").write_text(docker)
    for f in ("LICENSE", "NOTICE"):
        if (tdir / f).exists():
            shutil.copy(tdir / f, t / "environment" / f"upstream_{f}")
    (t / "solution" / "solve.sh").write_text(SOLVE)
    shutil.copy(tdir / "gold.patch", t / "solution" / "gold.patch")
    (t / "tests" / "test.sh").write_text(TESTSH)
    shutil.copy(tdir / "test.patch", t / "tests" / "test.patch")
    keep = ["instance_id", "repo", "language", "ecosystem", "base_commit", "FAIL_TO_PASS", "PASS_TO_PASS",
            "test_files", "test_packages", "test_runner", "package_manager", "spdx_license"]
    (t / "tests" / "task.json").write_text(json.dumps({k: row.get(k) for k in keep}, indent=2) + "\n")
    lang = row["language"]
    toml = f'''schema_version = "1.4"
artifacts = []

[task]
name = {toml_str(name)}
version = "1.0.0"
description = {toml_str(f"SafeSight Fresh Bug-Fix sample task: fix a real bug in {row['repo']} ({lang}), graded by execution.")}
authors = [{{ name = "Safe Sight Analytics, LLC" }}]
keywords = ["bug-fix", "swe-bench", "coding-agent", {toml_str(lang)}, "fresh"]

[metadata]
instance_id = {toml_str(iid)}
repo = {toml_str(row["repo"])}
language = {toml_str(lang)}
base_commit = {toml_str(row["base_commit"])}
upstream_license = {toml_str(row.get("spdx_license") or "")}
source = "SafeSight Fresh Bug-Fix Tasks free sample (https://huggingface.co/datasets/safesightanalytics/safesight-fresh-bugfix-tasks-sample)"

[verifier]
timeout_sec = 900.0

[agent]
timeout_sec = 1800.0

[environment]
network_mode = "no-network"
build_timeout_sec = 1200.0
os = "linux"
cpus = 2
memory_mb = 4096
workdir = "/repo"
'''
    (t / "task.toml").write_text(toml)
    (t / "README.md").write_text(f"# {name}\n\nHarbor-format packaging of `{iid}` from the SafeSight Fresh Bug-Fix Tasks free sample.\n\nSee `../README.md` for how to run and verify.\n")
    shutil.copy(tdir / "SOURCE.txt", t / "SOURCE.txt")

print("\n".join(names))
