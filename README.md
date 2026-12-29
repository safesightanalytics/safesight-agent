# SafeSight Agent (`safesight-agent`)

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25755202.svg)](https://doi.org/10.5281/zenodo.25755202)

[![CI](https://github.com/safesightanalytics/safesight-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/safesightanalytics/safesight-agent/actions/workflows/ci.yml)

[![PyPI](https://img.shields.io/pypi/v/safesight-agent.svg)](https://pypi.org/project/safesight-agent/)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

An open-source, pip-installable agent runtime, deterministic evaluation harness, and trajectory recording toolkit built by **Safe Sight Analytics, LLC**.

**Two public leaderboards you can submit to:**

| Leaderboard | What it measures | Current best |
|---|---|---|
| [SEC/CVE Agent Bench](https://huggingface.co/spaces/safesightanalytics/safesight-agent-bench-leaderboard) | Multi-step tool use over SEC filings and CVE records, 400 held-out tasks | Gemini 3.8 Flash, 96.25% |
| [Fresh Bug-Fix (monthly)](https://huggingface.co/spaces/safesightanalytics/safesight-fresh-bugfix-leaderboard) | Real bug fixes merged shortly before each monthly release, 30 held-out tasks | Gemini 3.8 Flash, 50% (Dec 2026) |

New here? Install from PyPI and run the bundled coding tasks with the zero-key mock backend in under a minute ([Quickstart](#quickstart)). To enter a leaderboard, see [Submit your model](#submit-your-model-to-the-leaderboards).

Run tool-using LLM agents on:
1. **SEC & CVE Research Environment** — 9 deterministic tools over SEC EDGAR 10-K/8-K filings and NVD/CISA KEV vulnerability records, with automated grading.
2. **CVE-Fix Coding Environment** — SWE-bench-style real-world security-fix tasks with sandboxed git checkouts, shell/edit tool loops, unified diff patch output, and local test-suite scoring.

Every run records structured **open JSONL trajectories** (`safesight.trajectory.v1`). **Opt-in sharing** is disabled by default; when you explicitly choose to share, the scrubber strips API keys, usernames, local paths, emails, and phone numbers and shows a complete preview before writing a local shareable bundle.

---

## Ecosystem Links

- **Source code:** [github.com/safesightanalytics/safesight-agent](https://github.com/safesightanalytics/safesight-agent)
- **Website:** [safesightanalytics.com](https://safesightanalytics.com)
- **Facebook:** [Safe Sight Analytics on Facebook](https://www.facebook.com/profile.php?id=61597969001932)
- **Fresh Bug-Fix Index:** [Safe Sight Fresh Bug-Fix Index](https://safesightanalytics.github.io/safesight-agent/)
- **SafeSight Agent Bench (460 SEC/CVE tasks):** [huggingface.co/datasets/safesightanalytics/safesight-agent-bench](https://huggingface.co/datasets/safesightanalytics/safesight-agent-bench)
- **Public Leaderboard:** [huggingface.co/spaces/safesightanalytics/safesight-agent-bench-leaderboard](https://huggingface.co/spaces/safesightanalytics/safesight-agent-bench-leaderboard)
- **CVE-Fix Tasks Free Sample (15 tasks):** [huggingface.co/datasets/safesightanalytics/safesight-cve-fix-tasks-sample](https://huggingface.co/datasets/safesightanalytics/safesight-cve-fix-tasks-sample)
- **Commercial Full Packs:**
  - [SafeSight CVE-Fix Tasks (Full Paid Pack)](https://payhip.com/b/Ihbny)
  - [SafeSight SEC & CVE Agent Trajectories Pack](https://payhip.com/b/GPgDs)

---

## Quickstart

### 1. Install

```bash
pip install safesight-agent
```

To work on the toolkit itself, clone this repository and run `pip install -e ".[dev]"` instead.

### 2. List bundled CVE-Fix free sample tasks

```bash
safesight tasks
```

### 3. Run with the zero-key mock backend (no API keys required)

**CVE-Fix coding tasks (with local harness scoring):**
```bash
safesight run \
  --env cve-fix \
  --provider mock \
  --mock-mode gold \
  --limit 2 \
  --eval \
  --output runs/cve_fix_mock.jsonl
```

**SEC/CVE research tasks** (download the public snapshot & `dev.jsonl` from [SafeSight Agent Bench](https://huggingface.co/datasets/safesightanalytics/safesight-agent-bench)):
```bash
safesight run \
  --env research \
  --provider mock \
  --tasks path/to/dev.jsonl \
  --snapshot-dir path/to/snapshot \
  --limit 5 \
  --output runs/research_mock.jsonl
```

### 4. Run with real LLM providers (Bring Your Own Key)

```bash
# OpenAI
export OPENAI_API_KEY="sk-..."
safesight run --env research --provider openai --model gpt-4o --tasks path/to/dev.jsonl --snapshot-dir path/to/snapshot --output runs/openai.jsonl

# OpenAI-compatible local server (vLLM, Ollama, LiteLLM)
safesight run --env research --provider openai-compat --base-url http://localhost:11434/v1 --model qwen2.5:14b --tasks path/to/dev.jsonl --snapshot-dir path/to/snapshot --output runs/local.jsonl

# Anthropic
export ANTHROPIC_API_KEY="sk-ant-..."
safesight run --env cve-fix --provider anthropic --model claude-sonnet-4-20250514 --limit 3 --eval --output runs/claude.jsonl

# Google Gemini
export GEMINI_API_KEY="..."
safesight run --env research --provider gemini --model gemini-3.5-flash-lite --tasks path/to/dev.jsonl --snapshot-dir path/to/snapshot --limit 5 --output runs/gemini.jsonl
```

### 5. Evaluate saved trajectories

```bash
# Research evaluation
safesight eval --env research --input runs/gemini.jsonl --tasks path/to/dev.jsonl --report runs/gemini_report.json

# CVE-Fix evaluation
safesight eval --env cve-fix --input runs/cve_fix_mock.jsonl --report runs/cve_fix_report.json
```

### 6. Opt-in Trajectory Sharing (Off by Default)

Sharing is **never** automatic. To prepare a scrubbed, reviewable bundle for the Hugging Face Community tab:

```bash
safesight share --input runs/gemini.jsonl --output-dir ./share_bundles
```

You will see an exact preview of record counts, models, fields, and redactions, and must explicitly confirm (or pass `--yes-share`) before anything is written. See [PRIVACY.md](PRIVACY.md) for full details.

---

## SafeSight Fresh Bug-Fix Leaderboard (monthly)

The [SafeSight Fresh Bug-Fix Leaderboard](https://huggingface.co/spaces/safesightanalytics/safesight-fresh-bugfix-leaderboard) scores coding agents on real bug fixes from pull requests merged shortly before each monthly release, so the fixes are unlikely to be in a model's training data. Each month adds about 30 held-out, execution-verified tasks across Go, Python, JavaScript and TypeScript.

The public task files are on Hugging Face: [safesightanalytics/safesight-fresh-bugfix-leaderboard](https://huggingface.co/datasets/safesightanalytics/safesight-fresh-bugfix-leaderboard). Gold patches and tests are held out and graded by Safe Sight Analytics.

The CVE-Fix coding environment in `safesight-agent` 0.2.0 runs these tasks. It checks out the repository at `base_commit`, lets the agent inspect and edit the code with `list_files`, `search_code`, `read_file`, `edit_file`, `str_replace`, `write_file`, `run_shell` and `git_diff`, and records the final unified diff, including new files. Each model turn counts as one step, and each tool result reports the steps remaining. If the step limit is reached, the current git diff is submitted automatically.

The shell runs inside bubblewrap when it is available, with no network. Host project files outside the checkout are not mounted; read-only toolchain caches are, and their paths can appear in command output. Git history after `base_commit` is pruned, so later commits, including the merged fix, are not readable from the checkout.

Do not pass `--eval`: the tests are held out, and Safe Sight Analytics grades submissions. Grading ignores changes the agent made to test files, so the held-out tests are the ones that run.

```bash
# Download data/2026-12.jsonl from the dataset page, then run an agent on it
safesight run \
  --env cve-fix \
  --provider gemini \
  --model gemini-3.5-flash-lite \
  --tasks 2026-12.jsonl \
  --max-steps 30 \
  --output runs/fresh_bugfix_2026-12.jsonl
```

Convert the recorded trajectories to the submission format (one row per task):

```bash
python3 - <<'PY'
import json
with open("runs/fresh_bugfix_2026-12.jsonl") as src, open("preds_my-model_2026-12.jsonl", "w") as dst:
    for line in src:
        rec = json.loads(line)
        dst.write(json.dumps({"instance_id": rec["task_id"], "model_patch": rec.get("final_output") or ""}) + "\n")
PY
```

Submit `preds_my-model_2026-12.jsonl` as described in the dataset's `SUBMISSION.md`. For submissions to either leaderboard, including the GitHub issue template, see [SUBMITTING.md](SUBMITTING.md). A task counts as resolved only if every FAIL_TO_PASS test passes and every PASS_TO_PASS test still passes.

---

## Harbor format (RL environments)

The 10-task public Fresh Bug-Fix free sample is also packaged as [Harbor](https://www.harborframework.com/docs/tasks) task folders in [`environments/harbor/fresh-bugfix-sample`](environments/harbor/fresh-bugfix-sample), the format used by Terminal-Bench. The same folders load in Prime Intellect's verifiers through its Harbor adapter. Each task has an instruction, a Dockerfile that checks out the repository before the fix and prunes later history, a reference solution, and a verifier that writes a 0/1 reward. On the sample, the reference solution scores 1 on all 10 tasks and an untouched checkout scores 0 on all 10.

```bash
harbor run -p environments/harbor/fresh-bugfix-sample -a oracle
```

Published on [Harbor Hub](https://hub.harborframework.com/orgs/safesightanalytics/datasets/fresh-bugfix-sample) as `safesightanalytics/fresh-bugfix-sample`. Download or run the published dataset with:

```bash
harbor download safesightanalytics/fresh-bugfix-sample
harbor run -d safesightanalytics/fresh-bugfix-sample -a oracle
```

---

## Submit your model to the leaderboards

You can run your own model on either public leaderboard with this harness and send us the results. We regrade every submission against held-out answers and add verified results. See [SUBMITTING.md](SUBMITTING.md) for the commands, output formats and the [submission issue template](https://github.com/safesightanalytics/safesight-agent/issues/new?template=leaderboard_submission.yml).

- [SafeSight Agent Bench Leaderboard](https://huggingface.co/spaces/safesightanalytics/safesight-agent-bench-leaderboard) (SEC/CVE tool use)
- [SafeSight Fresh Bug-Fix Leaderboard](https://huggingface.co/spaces/safesightanalytics/safesight-fresh-bugfix-leaderboard) (monthly coding)

## Documentation

- [SUBMITTING.md](SUBMITTING.md) — How to submit a model to the SafeSight leaderboards
- [environments/harbor/fresh-bugfix-sample](environments/harbor/fresh-bugfix-sample) — Fresh Bug-Fix free sample in Harbor format
- [docs/leaderboards-report.md](docs/leaderboards-report.md) — Technical report on both leaderboards
- [docs/TRAJECTORY_SCHEMA.md](docs/TRAJECTORY_SCHEMA.md) — Open JSONL trajectory schema (`safesight.trajectory.v1`)
- [PRIVACY.md](PRIVACY.md) — Opt-in sharing policy & automatic secret/PII scrubbing
- [CONTRIBUTING.md](CONTRIBUTING.md) — Development setup, tests, and contribution guidelines
- [data/LICENSE_DATA.txt](data/LICENSE_DATA.txt) — Licensing and upstream attribution for the bundled 15-task CVE-Fix free sample

## License

- Code in this repository is licensed under the **Apache License 2.0** (see [LICENSE](LICENSE)).
- Bundled CVE-Fix free sample metadata and task formatting are licensed under **CC-BY-4.0**, with upstream repository patches/tests retaining their permissive upstream licenses (MIT / Apache-2.0 / BSD). See [data/LICENSE_DATA.txt](data/LICENSE_DATA.txt).
