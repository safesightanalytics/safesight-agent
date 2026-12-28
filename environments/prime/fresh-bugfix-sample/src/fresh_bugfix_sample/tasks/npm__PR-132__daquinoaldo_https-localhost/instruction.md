# Bug Fix Task: fix: preserve proxy framing and relay refused upgrade responses

- **Repository:** `daquinoaldo/https-localhost` (typescript)
- **Affected area:** `src`

### Context

## Summary

Trimmed to dev-server essentials:

- reject requests that nominate framing headers in `Connection` or send both `Content-Length` and `Transfer-Encoding`
- restore chunked framing for streamed requests whose `Transfer-Encoding` was stripped as hop-by-hop
- stream the full body of a non-101 upgrade response with valid framing instead of dropping it

## Tests

- `pnpm run lint`
- `node --test-concurrency=1 --test test/proxy.test.ts` (9 pass)

🤖 Generated with [OpenCode](https://opencode.ai)

## Instructions
Fix the bug in `daquinoaldo/https-localhost` starting from the checked-out base commit. Make only the minimal source changes needed to resolve the issue, and ensure both the regression tests for this bug and the existing test suite pass.

## Instructions

- The repository `daquinoaldo/https-localhost` is checked out at the base commit `ebd0043825ff7b15af66e648f164e71b1825678f` in `/repo`.
- Edit the source code in `/repo` so the issue above is fixed.
- Do not modify test files. The grader restores test files and then applies its own tests, so edits to tests do not help.
- Your changes are graded automatically after you finish. Leave your edits in the working tree; you do not need to commit.
- There is no network access.
