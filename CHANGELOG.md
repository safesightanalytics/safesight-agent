# Changelog

All notable changes to `safesight-agent` are documented here.

## 0.2.1 — 2026-12-28

- Fixed the CVE-Fix checkout used by the README quickstart. Repositories were cached with `git clone --bare --filter=blob:none`, and the later local clone of that cache did not download the missing file contents, so the working tree had no source files. The mock gold run then submitted an unapplied patch file and scored resolved=False (passed=0/2). New caches are full bare clones, and caches left by older versions are filled in before checkout. The gold quickstart now resolves both tasks.

## 0.2.0 — 2026-12-28

Changes to the CVE-Fix coding environment, made after the first Fresh Bug-Fix leaderboard baselines (harness 0.1.0, 10-step limit) spent almost every step reading code and rarely edited a file.

### Agent loop

- New general coding prompt. It asks the agent to locate the bug quickly, edit with `edit_file` or `str_replace`, test when the toolchain is available, review with `git_diff`, and call `submit_patch`. The prompt no longer describes the task only as a security fix.
- The task prompt now states the step limit.
- Each tool result includes a step budget (`steps_used`, `steps_remaining`, `step_limit`). When 5 or fewer steps remain, the budget includes a warning to edit and submit.
- Steps are counted per model turn. A turn that calls several tools counts as one step. In 0.1.0 the limit was counted per tool call, and reaching it ended the episode inside the tool handler.
- If the model replies with plain text before any edit exists, it gets one reminder to keep using the tools. A later plain-text reply ends the episode and submits the current git diff.
- When the step limit is reached, the current git diff is submitted automatically.

### Tools

- Added `str_replace` (`old_str` / `new_str`) and `write_file`. `edit_file` also accepts `old_str` / `new_str` and `file_path`.
- `edit_file` ignores `N: ` line-number prefixes copied from `read_file` output, and retries a match when the file uses CRLF line endings.
- A successful edit returns the resulting diff for that file.
- `search_code` accepts `pattern` as well as `query`. `run_shell` accepts `cmd` as well as `command`.
- `submit` is accepted as an alias of `submit_patch`.
- The submitted patch includes new untracked files. Previously only changes to tracked files were recorded.
- Unknown tool names return the list of available tools.

### Sandbox leaks closed

Two ways an agent could see information it should not have were present in 0.1.0 and are closed in 0.2.0:

- **Later git history.** The checkout kept other refs, so commits after `base_commit`, including the merged fix, could be read with commands such as `git log --all` or `git show <sha>`. After checkout, the sandbox now removes remotes and every ref other than HEAD, expires the reflog, and prunes unreachable objects.
- **Host filesystem through the shell.** `run_shell` ran `bash -lc` in the checkout with no filesystem isolation, so a command could read files outside the repository, including harness files, datasets, or held-out answer files on the same machine. `run_shell` now runs inside bubblewrap when bubblewrap is available: only system directories, read-only toolchain caches, and the repository checkout (mounted at `/repo`) are visible, and the sandbox has no network. If bubblewrap is not available, the shell falls back to running without this isolation. Set `isolate_shell=False` or `SAFESIGHT_SHELL_ISOLATION=0` to turn isolation off.

The shell environment is reduced to `PATH`, locale, `TERM`, `TZ`, and offline toolchain settings (`GOPROXY=off`, `PIP_NO_INDEX=1`, and similar).

### Tests

- Added `tests/test_cve_fix_v020.py`. The suite has 14 tests, all passing.

### Leaderboard grading note

This note is about grading, not the harness itself. On the Fresh Bug-Fix leaderboard, some 0.2.0 baseline patches edited test files that the held-out test patch also changes. The hidden test patch then failed to apply (`test_patch_failed`), which scored those attempts unresolved even when the source change was correct. `grade_leaderboard.py` now drops test-file changes from a model patch before grading, so the held-out tests are applied to the source change. Gold patches do not touch test files, and the gold check stayed 30/30 and the empty check stayed 0/30 after this change.
