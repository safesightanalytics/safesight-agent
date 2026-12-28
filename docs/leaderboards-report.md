# Two Public Agent Leaderboards from Safe Sight Analytics: Held-Out SEC/CVE Tool Use and a Monthly Coding Benchmark

*Safe Sight Analytics, LLC · December 2026*

Safe Sight Analytics publishes two free, public leaderboards for AI agents, both run with the open-source [`safesight-agent`](https://github.com/safesightanalytics/safesight-agent) harness (Apache-2.0, `pip install safesight-agent`):

- **SafeSight Agent Bench** measures multi-step tool use on SEC EDGAR filing research and NVD / CISA KEV vulnerability research. It has 400 held-out test tasks.
- **SafeSight Fresh Bug-Fix** is a coding-agent leaderboard. Each month it adds a new slice of real bug fixes from pull requests merged shortly before release.

This report covers why we built them, how they are designed and graded, what the first baselines show, where they fall short, and how anyone can submit a model.

## Motivation

Two problems make many agent scores hard to compare over time.

**Contamination.** When a benchmark's tasks and answers are public and fixed, they can end up in later training data. A high score may then reflect memorization. Coding benchmarks built from public GitHub issues are especially exposed, because merged fixes and tests stay online.

**Saturation.** A static benchmark that strong models nearly solve stops separating them. A fixed set ages as models improve and as the set spreads.

Our two leaderboards approach these problems differently:

- Agent Bench keeps its **test answers private**. The 400 test prompts are public, but the answers are not, and Safe Sight Analytics grades every submission.
- Fresh Bug-Fix is **refreshed monthly** with bug fixes merged shortly before each release, so each slice is newer than the models being scored. Gold patches, test patches and test lists are held out.

Neither design removes contamination completely; see [Limitations](#limitations).

## SafeSight Agent Bench (SEC/CVE tool use)

- **Dataset:** [safesightanalytics/safesight-agent-bench](https://huggingface.co/datasets/safesightanalytics/safesight-agent-bench) (CC-BY-4.0)
- **Leaderboard:** [Agent Bench Leaderboard](https://huggingface.co/spaces/safesightanalytics/safesight-agent-bench-leaderboard)

### Tasks and environment

Agent Bench has 460 tasks: 60 public `dev` tasks with answers, for setup and debugging, and 400 held-out `test` tasks used for the leaderboard. Each split is half medium and half hard. The tasks fall into 10 families of 40 test tasks each:

| Domain | Families |
|---|---|
| SEC EDGAR | `sec_item_search_by_month`, `sec_compare_10k_dates`, `sec_financial_comparison`, `sec_company_activity_summary`, `sec_risk_and_ratio` |
| NVD / CISA KEV | `cve_kev_dossier`, `cve_vendor_kev_quarter_count`, `cve_cwe_severity_comparison`, `cve_kev_response_window` |
| Cross-domain | `cross_vendor_cyber_profile` |

Tasks ask for structured answers, such as counts, CIK lists, date differences, ratios and multi-field dossiers. They need roughly 2 to 6 or more tool calls: searching, joining records across filings, CVEs, CWEs and KEV entries, filtering by date, and computing values.

The agent works offline against a fixed 12.90 MB snapshot of public-domain U.S. government data: SEC EDGAR 10-K and 8-K filings, NIST NVD, the CISA KEV catalog and MITRE CWE. It has 9 deterministic tools: `search_filings`, `get_filing`, `get_excerpt`, `search_cves`, `get_cve`, `kev_lookup`, `get_cwe`, `calculator` and `date_diff`. The dataset card reports that the benchmark tasks are deduplicated by prompt, entity and answer against our training environment and free sample, with no entity overlap between `dev` and `test`.

### Grading

Grading is automatic and deterministic. Depending on the task, an answer is checked by normalized exact match, numeric comparison with a tolerance, set F1, or field by field for multi-field answers. The leaderboard reports **overall accuracy**, the share of the 400 test tasks passed, along with average score, average steps and average tool calls. A task that ends at the step limit or with an error is graded as an empty prediction.

### Results

Published results on the 400-task `test` split. The two model baselines were run by Safe Sight Analytics with `safesight-agent` v0.1.0 and a 12-step limit.

| Model / baseline | Type | Accuracy | Passed | Avg steps |
|---|---|---:|---:|---:|
| Scripted rule-based solver (oracle reference) | Non-LLM reference | 100.00% | 400/400 | 3.10 |
| gemini-3.8-flash | LLM agent | 96.25% | 385/400 | 4.29 |
| gemini-3.5-flash-lite | LLM agent | 92.50% | 370/400 | 3.01 |
| First-search-hit heuristic (trivial baseline) | Non-LLM baseline | 9.25% | 37/400 | 1.00 |

Per-family accuracy (% of 40 tasks):

| Family | gemini-3.8-flash | gemini-3.5-flash-lite |
|---|---:|---:|
| sec_item_search_by_month | 100.0 | 65.0 |
| sec_compare_10k_dates | 82.5 | 87.5 |
| sec_financial_comparison | 100.0 | 100.0 |
| sec_company_activity_summary | 100.0 | 100.0 |
| sec_risk_and_ratio | 95.0 | 100.0 |
| cve_kev_dossier | 100.0 | 100.0 |
| cve_vendor_kev_quarter_count | 100.0 | 97.5 |
| cve_cwe_severity_comparison | 100.0 | 100.0 |
| cve_kev_response_window | 100.0 | 100.0 |
| cross_vendor_cyber_profile | 85.0 | 75.0 |

The oracle shows every task can be solved with the available tools in about three steps on average. The trivial heuristic shows that a single lookup is not enough. Both models score above 92%, and the remaining errors cluster in a few families: `sec_compare_10k_dates` and `cross_vendor_cyber_profile` for both models, and `sec_item_search_by_month` for Flash-Lite. With scores this high, Agent Bench separates these two models only modestly.

## SafeSight Fresh Bug-Fix (monthly coding)

- **Dataset:** [safesightanalytics/safesight-fresh-bugfix-leaderboard](https://huggingface.co/datasets/safesightanalytics/safesight-fresh-bugfix-leaderboard) (CC-BY-4.0)
- **Leaderboard:** [Fresh Bug-Fix Leaderboard](https://huggingface.co/spaces/safesightanalytics/safesight-fresh-bugfix-leaderboard)

### Monthly slices

Each month adds a slice of about 30 tasks, labeled by month (`2026-12`, `2027-01`, and so on). Earlier slices stay available. Tasks come from bug-fix pull requests in permissively licensed open-source repositories, merged in a recent window. Every task is execution-verified: the pull request's new tests fail on the base commit and pass once the merged fix is applied, and existing tests keep passing. Slices do not overlap with each other or with our task packs. Scores are reported per month and are never averaged across months.

The first slice, **2026-12**, has 30 tasks from 25 repositories: Go 14, Python 8, TypeScript 5 and JavaScript 3. The pull requests were merged between December 10 and 27, 2026. The slice has 148 FAIL_TO_PASS tests and 5,244 PASS_TO_PASS tests. Licenses are MIT (24 tasks) and Apache-2.0 (6 tasks).

The public task files contain the repository, `base_commit`, problem statement, language, license and merge date. Gold source patches, test patches, FAIL_TO_PASS and PASS_TO_PASS lists, test commands, fix commits and pull-request links are held out.

The refresh is scripted (`scripts/refresh_leaderboard_month.py`): it mines recent bug-fix pull requests, verifies them by running tests, and checks each slice for overlap and leaked held-out fields.

### Agent environment

Tasks run in the CVE-Fix coding environment of `safesight-agent`. The harness checks out the repository at `base_commit` and gives the agent file, search, edit and shell tools (`list_files`, `search_code`, `read_file`, `edit_file`, `str_replace`, `write_file`, `run_shell`, `git_diff`). The agent returns a unified diff against `base_commit`. Each model turn counts as one step. If the step limit is reached, the current git diff is submitted automatically.

### Grading

The model's diff is applied to the base commit, then the held-out test patch is applied and the project's tests run. A task is **resolved** only if every FAIL_TO_PASS test passes and every PASS_TO_PASS test still passes. The leaderboard reports **% resolved**.

Changes a model makes to test files are removed from its patch before grading. Without that step, the held-out test patch could fail to apply (`test_patch_failed`), and a correct source fix could be scored unresolved just because the agent also edited a test. The grader also normalizes vitest and jest test IDs, which the raw harness records differently from the stored IDs. After these changes, the reference checks still hold: the gold patch resolves 30/30 and an empty patch resolves 0/30.

### Harness leaks in 0.1.0 and the fixes in 0.2.0

The first Fresh Bug-Fix baselines ran on harness 0.1.0 with a 10-step limit. Those agents spent almost every step reading code and rarely edited a file, so those runs are not listed. While preparing 0.2.0 we also found two ways an agent could see information it should not have. Both were present in 0.1.0 and are closed in 0.2.0:

1. **Later git history.** The checkout kept other refs, so commits after `base_commit`, including the merged fix, could be read with commands such as `git log --all` or `git show <sha>`. After checkout, the sandbox now removes remotes and every ref other than HEAD, expires the reflog and prunes unreachable objects.
2. **Host filesystem through the shell.** `run_shell` ran `bash -lc` in the checkout without filesystem isolation, so a command could read files outside the repository, including harness files, datasets or held-out answer files on the same machine. `run_shell` now runs inside bubblewrap when bubblewrap is available. Only system directories, read-only toolchain caches and the checkout are visible, and there is no network. If bubblewrap is not available, the shell falls back to running without this isolation.

Version 0.2.0 also changed the agent loop and raised the baseline step limit to 30. We report these leaks because disclosing and fixing them matters for credibility. Submitters should install bubblewrap so the shell isolation is active.

### Results

2026-12 slice, 30 tasks. The model baseline used `safesight-agent` 0.2.0 with a 30-step limit.

| Model / baseline | Resolved | % resolved | Go | Python | JavaScript | TypeScript |
|---|---:|---:|---:|---:|---:|---:|
| Gold patch (oracle reference) | 30/30 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| gemini-3.8-flash | 15/30 | 50.0% | 12/14 (85.7%) | 1/8 (12.5%) | 0/3 (0.0%) | 2/5 (40.0%) |
| gemini-3.5-flash-lite | pending | pending | — | — | — | — |
| Empty patch (no-change baseline) | 0/30 | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |

gemini-3.8-flash produced a non-empty patch on 25 of 30 tasks and averaged 29.93 steps, close to the 30-step limit. Results differ sharply by language: 12 of 14 Go tasks resolved, against 1 of 8 Python, 2 of 5 TypeScript and 0 of 3 JavaScript tasks. Per-language groups are small, so treat these splits as descriptive. The gemini-3.5-flash-lite run on 0.2.0 stopped partway and is listed as pending.

## Limitations

- **Small monthly slices.** About 30 tasks per month means one task is worth about 3.3 percentage points. Differences of a few tasks between models on one slice should not be read as meaningful. Later months add slices, but each month is scored separately.
- **Few models so far.** Each leaderboard has two model baselines from one provider, and one Fresh Bug-Fix entry is pending. Outside submissions would make them more informative.
- **Agent Bench is close to saturated for the models tested.** Both baselines are above 92%. Held-out answers prevent direct lookup, but the underlying SEC, NVD and KEV records are public, and the task formats are fixed.
- **Freshness is not a guarantee.** Fresh Bug-Fix reduces contamination risk by using recently merged fixes, but the fixes are public on GitHub once merged. Agents must be run without web access, and submissions that show web lookups of merged fixes are rejected. A model released after a slice's merge window could also have seen that slice.
- **Harness dependence.** Scores depend on the harness, prompt and step limit. Submissions must use the released `safesight-agent` harness without changes to its prompts, tools or agent loop, and the harness version and step limit are recorded on the leaderboard.
- **Shell isolation depends on bubblewrap.** Without it, the 0.2.0 shell runs without filesystem isolation.
- **Language and license coverage.** The 2026-12 slice covers four languages and permissively licensed repositories only.

## How to submit

Submitting is free; you use your own compute.

1. Install the released harness: `pip install "safesight-agent==0.2.0"`. It supports OpenAI, Anthropic, Gemini and any OpenAI-compatible endpoint with tool calling, such as vLLM, Ollama or LiteLLM.
2. **Agent Bench:** download the dataset and run the 400-task `test` split with `safesight run --env research ... --max-steps 12`. Send the trajectory file.
3. **Fresh Bug-Fix:** download the current month's tasks and run `safesight run --env cve-fix ... --max-steps 30` without `--eval`. Send the predictions file (`instance_id`, `model_patch`) and the trajectory file.
4. Open a [leaderboard submission issue](https://github.com/safesightanalytics/safesight-agent/issues/new?template=leaderboard_submission.yml) with the model name, organization, harness version, step limit and results archive.

We regrade every submission against the held-out answers. Self-reported scores are not used, and partial runs are not listed. Full instructions are in [SUBMITTING.md](https://github.com/safesightanalytics/safesight-agent/blob/main/SUBMITTING.md).

## Links

- Website: [safesightanalytics.com](https://safesightanalytics.com)
- Toolkit: [github.com/safesightanalytics/safesight-agent](https://github.com/safesightanalytics/safesight-agent) · [PyPI](https://pypi.org/project/safesight-agent/)
- Submission guide: [SUBMITTING.md](https://github.com/safesightanalytics/safesight-agent/blob/main/SUBMITTING.md)
- Changelog, including the 0.2.0 leak fixes: [CHANGELOG.md](https://github.com/safesightanalytics/safesight-agent/blob/main/CHANGELOG.md)
- Agent Bench: [leaderboard](https://huggingface.co/spaces/safesightanalytics/safesight-agent-bench-leaderboard) · [dataset](https://huggingface.co/datasets/safesightanalytics/safesight-agent-bench)
- Fresh Bug-Fix: [leaderboard](https://huggingface.co/spaces/safesightanalytics/safesight-fresh-bugfix-leaderboard) · [dataset](https://huggingface.co/datasets/safesightanalytics/safesight-fresh-bugfix-leaderboard)
