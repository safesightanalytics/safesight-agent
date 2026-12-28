# Bug Fix Task: fix(web): accept recurrence rules the scheduler already runs

- **Repository:** `kenn-io/kata` (go)
- **Affected area:** `internal/recurrence`

### Reported issue

**The web app shows "Invalid recurrence" for some repeat rules that work**

## The situation

My repeating task uses the rule `FREQ=MONTHLY;BYDAY=+1MO`, the first Monday of each month. The calendar standard, RFC 5545, allows the plus sign. Kata's scheduler understands the rule, but the web app shows "Invalid recurrence".

I ran both parsers on `ffbd82d4`. From January 1, 2026, the scheduler gives January 5 for `+1MO` and for `1MO`. The web code shows "Monthly on the 1st Monday" for `1MO` and "Invalid recurrence" for `+1MO`. `BYMONTHDAY=+5` has the same problem. I did not open the app in a browser.

On `4884a94e` I found two more rules that the scheduler accepts and the web code calls invalid:

| Rule | First date from January 1, 2027 | Web code |
| --- | --- | --- |
| `RRULE:FREQ=WEEKLY;BYDAY=MO`, copied with the name from a calendar file | January 4 | unknown property RRULE:FREQ |
| `FREQ=YEARLY;BYEASTER=0`, every Easter Sunday; not part of the standard | March 28 | unknown property BYEASTER |

## What works today, and why it is not enough

[Description truncated for brevity.]

## Instructions
Fix the bug in `kenn-io/kata` starting from the checked-out base commit. Make only the minimal source changes needed to resolve the issue, and ensure both the regression tests for this bug and the existing test suite pass.

## Instructions

- The repository `kenn-io/kata` is checked out at the base commit `ba04e3e97300f4fb8cda846ad79c1289a2ffa6dd` in `/repo`.
- Edit the source code in `/repo` so the issue above is fixed.
- Do not modify test files. The grader restores test files and then applies its own tests, so edits to tests do not help.
- Your changes are graded automatically after you finish. Leave your edits in the working tree; you do not need to commit.
- There is no network access.
