# SafeSight Fresh Bug-Fix Sample in Harbor Format

10 public sample tasks from [SafeSight Fresh Bug-Fix Tasks](https://huggingface.co/datasets/safesightanalytics/safesight-fresh-bugfix-tasks-sample), packaged as [Harbor](https://www.harborframework.com/docs/tasks) task folders (the format used by Terminal-Bench). Published by **Safe Sight Analytics, LLC**.

Each task is a real bug fix from a pull request merged in the 30 days before the December 2026 release, taken from a permissively licensed open-source repository (Go, Python or TypeScript). The agent gets the repository at the commit before the fix and a neutral description of the bug. After the agent stops, the grader restores the test files, applies the upstream test patch, runs the tests, and gives reward 1 only if every FAIL_TO_PASS test passes and every PASS_TO_PASS test still passes.

The same folders also load in Prime Intellect's verifiers through its Harbor adapter (`HarborTaskset`), and HUD can import Harbor bundles.

## Harbor Hub

Published on [Harbor Hub](https://hub.harborframework.com/orgs/safesightanalytics/datasets/fresh-bugfix-sample) as `safesightanalytics/fresh-bugfix-sample`. Download or run the published dataset with:

```bash
harbor download safesightanalytics/fresh-bugfix-sample
harbor run -d safesightanalytics/fresh-bugfix-sample -a oracle
```

## Layout

```
fresh-bugfix-sample/
├── dataset.toml              # Harbor dataset manifest (safesightanalytics/fresh-bugfix-sample)
├── <instance_id>/
│   ├── instruction.md        # problem statement the agent reads
│   ├── task.toml             # limits, resources, no network at run time
│   ├── environment/Dockerfile
│   ├── solution/solve.sh     # reference solution (applies the upstream fix)
│   ├── solution/gold.patch
│   ├── tests/test.sh         # verifier entrypoint, writes /logs/verifier/reward.txt
│   ├── tests/grade.py
│   ├── tests/test.patch      # upstream tests, added only at grading time
│   └── tests/task.json       # FAIL_TO_PASS / PASS_TO_PASS lists and test command
└── tools/                    # generator and local checker
```

Each Dockerfile clones the upstream repository at the base commit and removes every other ref, the reflog and unreachable objects, so later commits, including the merged fix, cannot be read from the checkout. The container has no network while the agent works.

## Run with Harbor

```bash
pip install harbor
# whole sample
harbor run -p environments/harbor/fresh-bugfix-sample -a <agent> -m <model>
# check the tasks themselves: the reference solution should score 1, doing nothing should score 0
harbor run -p environments/harbor/fresh-bugfix-sample -a oracle
harbor run -p environments/harbor/fresh-bugfix-sample -a nop
```

## Check without Docker

```bash
python3 tools/verify_harbor_local.py . /path/to/bare-repo-cache report.json
```

This clones each repository from a local bare-clone cache, checks out the base commit, prunes later history, installs dependencies, and runs each task's verifier twice: on the untouched checkout and after the reference solution.

Verification on Dec 28, 2026 (without Docker, because Docker was not available on the build machine):

| Check | Result |
|---|---|
| Harbor 0.24.0 loads every task and the dataset manifest | 10/10 |
| Reference solution scores 1 (oracle) | 10/10 |
| Untouched checkout scores 0 (nop) | 10/10 |
| Docker image builds | not run |

## Monthly leaderboard

The public monthly leaderboard uses held-out tasks and held-out tests, graded by Safe Sight Analytics: [Fresh Bug-Fix Leaderboard](https://huggingface.co/spaces/safesightanalytics/safesight-fresh-bugfix-leaderboard). Only this free sample is packaged here with its reference solutions and tests. Custom task sets, private evaluation sets and monthly refreshes in Harbor format: matthew@safesightanalytics.com.

## License

Packaging, problem statements and grader: CC-BY-4.0, Safe Sight Analytics, LLC. Upstream code, patches and tests keep their own permissive licenses (MIT, Apache-2.0 or BSD-3-Clause); each task keeps the upstream LICENSE as `environment/upstream_LICENSE`. See [LICENSE.txt](LICENSE.txt).
