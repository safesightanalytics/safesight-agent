# Privacy & Opt-In Trajectory Sharing Policy

Safe Sight Analytics, LLC built `safesight-agent` with strict **local-first, opt-in-only** data sharing.

## Core Guarantees

1. **Off by Default:** Running `safesight run` or `safesight eval` never uploads telemetry, prompts, trajectories, or environment variables anywhere.
2. **Explicit Consent Required:** Creating a shareable bundle requires running `safesight share` (or passing `--share` to `safesight run`) **and** confirming after seeing an exact preview of the records, models, fields, and redactions (or explicitly passing `--yes-share`).
3. **Local Bundle by Default:** By default, `safesight share` writes a local `.tar.gz` archive (`trajectories_scrubbed.jsonl`, `manifest.json`, and `HOW_TO_SUBMIT.txt`) so you can inspect every byte before submitting it to the [SafeSight Agent Bench Community tab](https://huggingface.co/datasets/safesightanalytics/safesight-agent-bench/discussions). An optional `--endpoint` flag is available only if you configure your own upload server.
4. **Subprocess Secret Isolation:** The CVE-Fix coding sandbox strips environment variables matching `API_KEY`, `SECRET`, `TOKEN`, `PASSWORD`, `CREDENTIAL`, `PRIVATE_KEY`, and `AUTH` before executing agent shell commands.

## Automatic Scrubbing Before Sharing

Before any share bundle is created, `safesight_agent.sharing.scrubber` recursively scans every string in every trajectory record and replaces:

- **API keys & tokens:** OpenAI (`sk-...`), Anthropic (`sk-ant-...`), Gemini (`AIza...`), GitHub (`ghp_...`, `github_pat_...`), Hugging Face (`hf_...`), AWS (`AKIA...`), Slack (`xox...`), Bearer tokens, PEM private keys, and generic `api_key=...` / `password=...` patterns.
- **Local paths & usernames:** Unix home directories (`/home/<user>`, `/Users/<user>`, `/root`), Windows user directories (`C:\Users\<user>`), your active home directory path, and your OS username.
- **Personal contact data:** Email addresses, US phone numbers, and SSNs.

## How Shared Trajectories Are Used

When you voluntarily submit a scrubbed trajectory bundle to Safe Sight Analytics:
- Trajectories may be aggregated, analyzed, used for leaderboard reporting, and included in open or commercial Safe Sight Analytics agent trajectory datasets.
- Do not include proprietary source code or confidential data in trajectories you choose to share.
