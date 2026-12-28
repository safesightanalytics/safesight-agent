# Bug Fix Task: fix(revenue): scope over_refunded diagnostics to matching purchase currency

- **Repository:** `RavelloH/InsightFlare` (typescript)
- **Affected area:** `src/lib/edge/events`

### Context

## Summary

Fixes a cross-currency leak and refund misattribution bug in `queryRevenueDiagnostics` (`src/lib/edge/events/revenue.ts`):

- Previously, `window.currency` was only applied in the `refunds` CTE, while `orders` grouped all refund order IDs from `refunds` and `over_refunded` joined `@purchase` events without checking purchase currency. A currency-filtered query (e.g., `currency: "EUR"`) for an over-refunded `USD` order that also received a `EUR` refund emitted a `USD` `over_refunded` issue attributed to the `EUR` refund's `eventId` and `occurredAt`, and an unfiltered query attributed `over_refunded` to the later mismatched `EUR` refund.
- Built the `orders` CTE from `matched` instead of `refunds`, filtering to `purchase IS NOT NULL AND json_extract(purchase, '$.currency') = currency` before grouping by `order_id`, carrying `currency`, and computing `max(occurred_at)` / `event_id` strictly from matching-currency refunds.
- Added `AND json_extract(p.properties_json, '$.currency

[Description truncated for brevity.]

## Instructions
Fix the bug in `RavelloH/InsightFlare` starting from the checked-out base commit. Make only the minimal source changes needed to resolve the issue, and ensure both the regression tests for this bug and the existing test suite pass.

## Instructions

- The repository `RavelloH/InsightFlare` is checked out at the base commit `dbc01f0bee3865d2b1c07349a98c4b042187b64f` in `/repo`.
- Edit the source code in `/repo` so the issue above is fixed.
- Do not modify test files. The grader restores test files and then applies its own tests, so edits to tests do not help.
- Your changes are graded automatically after you finish. Leave your edits in the working tree; you do not need to commit.
- There is no network access.
