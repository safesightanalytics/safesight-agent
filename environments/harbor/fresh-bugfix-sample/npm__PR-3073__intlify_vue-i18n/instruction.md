# Bug Fix Task: fix(shared): fix code frames of messages with CRLF, which could hang t() in development

- **Repository:** `intlify/vue-i18n` (typescript)
- **Affected area:** `packages/shared/src`

### Context

### Description

The `v11` side of #3070 by .

`generateCodeFrame()` counted a CRLF line end as one character. In development, the code frame of a compile error was wrong for a message with CRLF:

- the `^` was shifted to the right by one column for each CRLF before it
- after many lines, there was no code frame at all
- if the error covers a range, the function could run forever, so `t()` froze the browser tab or the server. With 11.6.0, this happens for `'line 1\r\nline 2\r\nline 3\r\nprice {amount:number}'`

As on `master`, the length of each line end is now counted. An error at the first character of a line is also shown on that line now, not after the end of the line before it. This is the only change for messages with LF.

Production builds do not make code frames, so `t()` is not affected there.

Two tests are new here: a position after many CRLF lines, and a range over three CRLF lines. They will be added to `master` in a separate PR.

## Summary by CodeRabbit

[Description truncated for brevity.]

## Instructions
Fix the bug in `intlify/vue-i18n` starting from the checked-out base commit. Make only the minimal source changes needed to resolve the issue, and ensure both the regression tests for this bug and the existing test suite pass.

## Instructions

- The repository `intlify/vue-i18n` is checked out at the base commit `339bd57a6c69321b998f297019b0739e356385ca` in `/repo`.
- Edit the source code in `/repo` so the issue above is fixed.
- Do not modify test files. The grader restores test files and then applies its own tests, so edits to tests do not help.
- Your changes are graded automatically after you finish. Leave your edits in the working tree; you do not need to commit.
- There is no network access.
