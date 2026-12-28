# Bug Fix Task: fix(compose): make vim t work when its target is the next character

- **Repository:** `gammons/slk` (go)
- **Affected area:** `internal/ui/vimedit`

### Context

In the compose box's vim mode, `t` with its target right after the cursor counts as a failed motion, so the operator does nothing. With the cursor on `a` in `(a)`, `ct)` leaves the `a` in place and stays in normal mode, and `dt)` does nothing. In vim they change and delete the `a`.

`find` no longer rejects a target equal to the cursor. A plain `t` still leaves the cursor where it is, and `dT` next to its target still deletes nothing.

New cases in `TestEditing` cover `dt`, `ct`, `dT` and `t`; the first two fail on main. `go vet ./...` is clean. I ran `go test ./...` on Windows, without `-race`. The failures there (golden screens, file modes, sockets) also happen on main.

## Instructions
Fix the bug in `gammons/slk` starting from the checked-out base commit. Make only the minimal source changes needed to resolve the issue, and ensure both the regression tests for this bug and the existing test suite pass.

## Instructions

- The repository `gammons/slk` is checked out at the base commit `70fef2c1b86f3fefe67ba29fa93f3f1109f6d6bb` in `/repo`.
- Edit the source code in `/repo` so the issue above is fixed.
- Do not modify test files. The grader restores test files and then applies its own tests, so edits to tests do not help.
- Your changes are graded automatically after you finish. Leave your edits in the working tree; you do not need to commit.
- There is no network access.
