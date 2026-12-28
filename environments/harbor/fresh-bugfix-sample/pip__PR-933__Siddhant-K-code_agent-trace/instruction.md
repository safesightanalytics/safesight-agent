# Bug Fix Task: Fix Cypress spec path detection

- **Repository:** `Siddhant-K-code/agent-trace` (python)
- **Affected area:** `src/agent_trace`

### Reported issue

**[Bug]: Cypress specs are not treated as test files**

### Problem

`is_test_path` in `src/agent_trace/coverage_report.py` decides which files are tests. It matches `*.spec.ts`, `*.test.tsx`, `test_*.py`, `__tests__/` and folders such as `tests/` and `spec/`, but not Cypress spec names:

| Path | `is_test_path` on `main` |
|---|---|
| `cypress/e2e/login.cy.ts` | `False` |
| `cypress/e2e/login.cy.js` | `False` |
| `cypress/integration/login_spec.js` | `False` |
| `e2e/login.spec.ts` | `True` |

Two things follow:

- A session that adds `it.skip(...)` to `cypress/e2e/login.cy.ts` gets no suppression fact in `review`, because `.skip(` and `.only(` only count in a test file. The same line in `e2e/login.spec.ts` is reported.
- `coverage` treats a Cypress spec as source code to cover.

### Proposed change

- Count `.cy.` names as tests, as `.test.` and `.spec.` are: add `cy` to the `(?:test|spec)` group in `_TEST_NAME_RE`.
- Count `_spec.js`, `_spec.jsx`, `_spec.ts` and `_spec.tsx`, as `_spec.rb` is. Cypress 9 and Jasmine use these names.
- Leave `cypress/support/` files and `cypress.config.ts` alone, since they aren't tests.

### Where to change

[Description truncated for brevity.]

## Instructions
Fix the bug in `Siddhant-K-code/agent-trace` starting from the checked-out base commit. Make only the minimal source changes needed to resolve the issue, and ensure both the regression tests for this bug and the existing test suite pass.

## Instructions

- The repository `Siddhant-K-code/agent-trace` is checked out at the base commit `9d567d4b673f95c9a4f758d6243733199dfc61e4` in `/repo`.
- Edit the source code in `/repo` so the issue above is fixed.
- Do not modify test files. The grader restores test files and then applies its own tests, so edits to tests do not help.
- Your changes are graded automatically after you finish. Leave your edits in the working tree; you do not need to commit.
- There is no network access.
