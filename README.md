# SafeSight Agent (`safesight-agent`)

[![CI](https://github.com/safesightanalytics/safesight-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/safesightanalytics/safesight-agent/actions/workflows/ci.yml)

An open-source, pip-installable agent runtime, deterministic evaluation harness, and trajectory recording toolkit built by **Safe Sight Analytics, LLC**.

Run tool-using LLM agents on:
1. **SEC & CVE Research Environment** — 9 deterministic tools over SEC EDGAR 10-K/8-K filings and NVD/CISA KEV vulnerability records, with automated grading.
2. **CVE-Fix Coding Environment** — SWE-bench-style real-world security-fix tasks with sandboxed git checkouts, shell/edit tool loops, unified diff patch output, and local test-suite scoring.

Every run records structured **open JSONL trajectories** (`safesight.trajectory.v1`). **Opt-in sharing** is disabled by default; when you explicitly choose to share, the scrubber strips API keys, usernames, local paths, emails, and phone numbers and shows a complete preview before writing a local shareable bundle.

---

## Ecosystem Links

- **Source code:** [github.com/safesightanalytics/safesight-agent](https://github.com/safesightanalytics/safesight-agent)
- **Website:** [safesightanalytics.com](https://safesightanalytics.com)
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
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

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

## Documentation

- [docs/TRAJECTORY_SCHEMA.md](docs/TRAJECTORY_SCHEMA.md) — Open JSONL trajectory schema (`safesight.trajectory.v1`)
- [PRIVACY.md](PRIVACY.md) — Opt-in sharing policy & automatic secret/PII scrubbing
- [CONTRIBUTING.md](CONTRIBUTING.md) — Development setup, tests, and contribution guidelines
- [data/LICENSE_DATA.txt](data/LICENSE_DATA.txt) — Licensing and upstream attribution for the bundled 15-task CVE-Fix free sample

## License

- Code in this repository is licensed under the **Apache License 2.0** (see [LICENSE](LICENSE)).
- Bundled CVE-Fix free sample metadata and task formatting are licensed under **CC-BY-4.0**, with upstream repository patches/tests retaining their permissive upstream licenses (MIT / Apache-2.0 / BSD). See [data/LICENSE_DATA.txt](data/LICENSE_DATA.txt).
