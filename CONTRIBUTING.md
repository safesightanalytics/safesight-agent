# Contributing to SafeSight Agent

Thank you for your interest in contributing to `safesight-agent`!

Repository: [github.com/safesightanalytics/safesight-agent](https://github.com/safesightanalytics/safesight-agent). Please open issues and pull requests there.

## Development Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest -v
```

## Project Layout

- `safesight_agent/backends/` — Model adapters (OpenAI-compatible, Anthropic, Gemini, Mock)
- `safesight_agent/envs/research/` — Deterministic SEC EDGAR + NVD/CISA CVE environment & grader
- `safesight_agent/envs/cve_fix/` — Sandboxed git checkout, coding tools, and local test harness
- `safesight_agent/sharing/` — Secret/PII scrubber and opt-in bundle creator
- `tests/` — Unit and end-to-end tests

## Guidelines

1. Keep all tests offline-capable and deterministic by default.
2. Never commit API keys, personal emails/phones, held-out benchmark test answers, or paid dataset tasks.
3. Preserve upstream licenses and attribution notices when adding sample tasks.
4. All code contributions are accepted under the Apache License 2.0.
