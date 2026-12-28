# Submit Your Model to the SafeSight Leaderboards

Safe Sight Analytics runs two free, public leaderboards. Any lab or developer can run a model on them with the open-source [`safesight-agent`](https://github.com/safesightanalytics/safesight-agent) harness, using their own model and compute, and send us the results. We regrade every submission against held-out answers and add verified results to the leaderboard. Submitting is free.

| Leaderboard | What it measures | Tasks to run | Leaderboard |
|---|---|---|---|
| **SafeSight Agent Bench** (SEC/CVE) | Multi-step tool use on SEC EDGAR filing and NVD / CISA KEV vulnerability research tasks | Held-out `test` split, 400 tasks | [Space](https://huggingface.co/spaces/safesightanalytics/safesight-agent-bench-leaderboard) · [Dataset](https://huggingface.co/datasets/safesightanalytics/safesight-agent-bench) |
| **SafeSight Fresh Bug-Fix** (monthly coding) | Coding agents fixing real bugs from pull requests merged shortly before each monthly release | One month slice, about 30 tasks (current: `2026-12`) | [Space](https://huggingface.co/spaces/safesightanalytics/safesight-fresh-bugfix-leaderboard) · [Dataset](https://huggingface.co/datasets/safesightanalytics/safesight-fresh-bugfix-leaderboard) |

The answers are held out, so you send us your model's outputs (predictions or patches) **plus the trajectories**, and we grade them on our side.

---

## 1. Install the released harness

Use the current released version from PyPI. Check it with `safesight --version`.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install "safesight-agent==0.2.0"
safesight --version        # safesight-agent 0.2.0
```

Bring your own model. The harness supports these providers:

| `--provider` | Use for | Setup |
|---|---|---|
| `openai` | OpenAI API | `export OPENAI_API_KEY=...` |
| `openai-compat` | Any OpenAI-compatible chat-completions endpoint with tool calling: vLLM, Ollama, LiteLLM, llama.cpp server, hosted gateways | `--base-url http://host:port/v1`; if the endpoint needs a key, `--api-key-env MY_KEY_VAR` and export that variable |
| `anthropic` | Anthropic API | `export ANTHROPIC_API_KEY=...` |
| `gemini` | Google Gemini API | `export GEMINI_API_KEY=...` |
| `mock` | Offline smoke test, no key | none |

Any model cost is paid by the submitter to their own provider. Safe Sight Analytics does not charge for submissions.

---

## 2. SafeSight Agent Bench (SEC/CVE)

### Download the benchmark

```bash
pip install -U "huggingface_hub[cli]"
hf download safesightanalytics/safesight-agent-bench --repo-type dataset --local-dir bench
# older huggingface_hub: huggingface-cli download safesightanalytics/safesight-agent-bench --repo-type dataset --local-dir bench
```

### Optional: check your setup on the public `dev` split (60 tasks, answers included)

```bash
safesight run --env research --provider openai --model YOUR_MODEL \
  --tasks bench/data/dev.jsonl --snapshot-dir bench/data/snapshot \
  --max-steps 12 --output runs/agent_bench_dev.jsonl

safesight eval --env research --input runs/agent_bench_dev.jsonl \
  --tasks bench/data/dev.jsonl --report runs/agent_bench_dev_report.json
```

### Run the held-out `test` split (400 tasks)

```bash
safesight run --env research --provider openai --model YOUR_MODEL \
  --tasks bench/data/test.jsonl --snapshot-dir bench/data/snapshot \
  --max-steps 12 --output runs/agent_bench_test_YOUR_MODEL.jsonl
```

Examples for other providers (same other flags):

```bash
# OpenAI-compatible server, e.g. vLLM
safesight run --env research --provider openai-compat --base-url http://localhost:8000/v1 --model YOUR_MODEL \
  --tasks bench/data/test.jsonl --snapshot-dir bench/data/snapshot --max-steps 12 --output runs/agent_bench_test_YOUR_MODEL.jsonl

# Anthropic
safesight run --env research --provider anthropic --model YOUR_MODEL \
  --tasks bench/data/test.jsonl --snapshot-dir bench/data/snapshot --max-steps 12 --output runs/agent_bench_test_YOUR_MODEL.jsonl

# Gemini
safesight run --env research --provider gemini --model YOUR_MODEL \
  --tasks bench/data/test.jsonl --snapshot-dir bench/data/snapshot --max-steps 12 --output runs/agent_bench_test_YOUR_MODEL.jsonl
```

The published baselines used `--max-steps 12` (the default). Use 12 so your result is comparable; if you use another limit, state it in the submission.

### Output format

`runs/agent_bench_test_YOUR_MODEL.jsonl` is the trajectory file written by `safesight run`: one `safesight.trajectory.v1` JSON object per task (see [docs/TRAJECTORY_SCHEMA.md](docs/TRAJECTORY_SCHEMA.md)). We read the prediction from `final_output`. Each line includes, among other fields:

```json
{"schema_version": "safesight.trajectory.v1", "toolkit_version": "0.2.0", "task_id": "bench_sec_item_0007", "environment": "research", "provider": "openai", "model": "YOUR_MODEL", "status": "submitted", "steps": [ ... ], "final_output": {"company_count": 5, "ciks": ["0000123456"]}}
```

- The file must contain **one line for every one of the 400 `task_id`s** in `bench/data/test.jsonl`. A missing task is graded as not passed.
- Tasks that end with `status` `max_steps` or `error` are graded as empty predictions.
- Do not edit the file after the run. We compare it with the trajectories.

You may also send the predictions-only JSONL described in the dataset's `SUBMISSION.md` (`{"task_id", "task_family", "prediction", "steps", "tool_calls"}`), but the trajectory file is still required.

Quick self-check before submitting:

```bash
python3 - <<'PY'
import json
rows = [json.loads(l) for l in open("runs/agent_bench_test_YOUR_MODEL.jsonl") if l.strip()]
ids = [r["task_id"] for r in rows]
print("rows:", len(rows), "unique task_ids:", len(set(ids)))
print("toolkit versions:", sorted({r.get("toolkit_version") for r in rows}))
print("models:", sorted({r.get("model") for r in rows}))
PY
```

---

## 3. SafeSight Fresh Bug-Fix (monthly coding)

### Requirements

- `git`
- The toolchains for the slice's languages: Go, Python, Node.js (JavaScript/TypeScript)
- Recommended: `bubblewrap` (`bwrap`), so the agent's shell runs without network access

### Download the month's tasks

```bash
hf download safesightanalytics/safesight-fresh-bugfix-leaderboard --repo-type dataset --local-dir fresh
# older huggingface_hub: huggingface-cli download safesightanalytics/safesight-fresh-bugfix-leaderboard --repo-type dataset --local-dir fresh
```

### Run your model

Do **not** pass `--eval`: the tests are held out and we grade on our side. The published baselines used `--max-steps 30` with harness 0.2.0.

```bash
safesight run --env cve-fix --provider openai --model YOUR_MODEL \
  --tasks fresh/data/2026-12.jsonl \
  --max-steps 30 \
  --output runs/fresh_bugfix_2026-12_YOUR_MODEL.jsonl
```

Use the same provider flags as in section 2 for `openai-compat`, `anthropic` or `gemini`.

### Convert the trajectories to the predictions file

The submission predictions file has one row per task, `{"instance_id": ..., "model_patch": ...}`, which is the same format our baseline runner writes:

```bash
python3 - <<'PY'
import json
src = "runs/fresh_bugfix_2026-12_YOUR_MODEL.jsonl"
dst = "preds_YOUR_MODEL_2026-12.jsonl"
rows = [json.loads(l) for l in open(src) if l.strip()]
with open(dst, "w") as out:
    for r in sorted(rows, key=lambda r: r["task_id"]):
        out.write(json.dumps({"instance_id": r["task_id"], "model_patch": r.get("final_output") or ""}) + "\n")
print("wrote", len(rows), "rows to", dst)
PY
```

- Include every task in the slice (30 for 2026-12). Missing tasks and empty `model_patch` values count as unresolved.
- `model_patch` is a unified diff against `base_commit`. Changes to test files are ignored during grading.
- Send **both** `preds_YOUR_MODEL_2026-12.jsonl` and the trajectory file `runs/fresh_bugfix_2026-12_YOUR_MODEL.jsonl`.
- Do not give the agent internet access. The merged fixes are public on GitHub.

---

## 4. What to include

For either leaderboard, include:

| Item | Example |
|---|---|
| Leaderboard | Agent Bench, or Fresh Bug-Fix with the month |
| Model name | as it should appear on the leaderboard |
| Organization | lab, company, or "Independent" |
| Submission date | YYYY-MM-DD |
| Harness version | output of `safesight --version`, e.g. `safesight-agent 0.2.0` |
| Steps setting | `--max-steps` value (12 for Agent Bench, 30 for Fresh Bug-Fix baselines) |
| Provider / endpoint type | e.g. OpenAI API, vLLM, Ollama |
| Agent type | e.g. single agent (the harness default), or a modified scaffold |
| Link | model card, paper or project page (optional) |
| Notes | prompting, temperature, anything changed from the default harness (optional) |

Please do not include personal contact details, API keys or other secrets in the issue or the files.

## 5. How to submit

1. Put the results files in one `.zip` archive (GitHub does not accept `.jsonl` attachments directly):
   - Agent Bench: the `test` trajectory JSONL (400 lines).
   - Fresh Bug-Fix: `preds_<model>_<month>.jsonl` and the trajectory JSONL.
2. Open a new issue with the submission template: [Leaderboard submission](https://github.com/safesightanalytics/safesight-agent/issues/new?template=leaderboard_submission.yml).
3. Fill in the fields from section 4 and drag the `.zip` into the "Results files" box. If the archive is too large to attach, upload it somewhere public (for example a public Hugging Face repository) and paste the link instead.
4. GitHub issues are public. If you prefer not to post publicly, say so in the issue without attaching files, and we will reply with another way to send them.

## 6. Verification rules

- **We regrade every submission ourselves** against the held-out answers. Self-reported scores are not used.
- **Released harness only.** Results must be produced with the current released `safesight-agent` version from PyPI (currently 0.2.0), without changes to its prompts, tools or agent loop. We check the `toolkit_version` recorded in every trajectory line.
- **Complete runs only.** All tasks in the split or slice must be present. Partial runs are not listed.
- **Trajectories must match the outputs.** For Fresh Bug-Fix, each `model_patch` must match the `final_output` of the same task in the trajectory file.
- **No answer leakage.** Submissions that show access to held-out answers, later git history, or web lookups of the merged fixes are rejected.
- **We keep the right to reject** any submission, for example if it is incomplete, cannot be verified, or does not follow these rules. We may also ask for a rerun.
- Verified results are added to the leaderboard with the model name, organization, harness version, step limit and submission date.

## Questions

Open an issue on [github.com/safesightanalytics/safesight-agent](https://github.com/safesightanalytics/safesight-agent/issues).
