# Bug Fix Task: buildifier: resolve table paths in config files relative to the config file

- **Repository:** `bazel-contrib/buildtools` (go)
- **Affected area:** `buildifier/config`

### Reported issue

**use .buildifier-tables.json file without specifying on CLI**

We need to use a custom tables.json file with --add_tables or --tables. But it would help if we did not need to specify it on the command line each time. Some integrations such as VSCode auto-download buildifier and auto-run it.

Fixes could include:
* if .buildifier-tables.json exists in root of workspace, use it
* add config option to .buildifier.json file with the path to tables.json (and whether it is an -add_tables or --tables)
* allow buildifier-tables.json content to be embedded inside .buildifier.json

Maybe I have missed something and this is already there -- if so it would be helpful to know. Thanks for a great tool!

## Instructions
Fix the bug in `bazel-contrib/buildtools` starting from the checked-out base commit. Make only the minimal source changes needed to resolve the issue, and ensure both the regression tests for this bug and the existing test suite pass.

## Instructions

- The repository `bazel-contrib/buildtools` is checked out at the base commit `dab6f7d1b346e70de5a3bedfc1724f2f20226b90` in `/repo`.
- Edit the source code in `/repo` so the issue above is fixed.
- Do not modify test files. The grader restores test files and then applies its own tests, so edits to tests do not help.
- Your changes are graded automatically after you finish. Leave your edits in the working tree; you do not need to commit.
- There is no network access.
