---
name: review-diff
description: Review the current branch against Slotwise rules. Use before opening a pull request or when asked to review changes.
---
## The change
!`git diff main...HEAD`

## What to check, in this order
1. Tenant isolation: does every new query filter by `actor.org_id`?
2. Permissions: does every new service call `actor.require(...)` first?
3. Money: integers in paise, no float, no rounding in the browser.
4. Transactions: is the audit row written with the change it describes?
5. Tests: would each new test fail if the feature were removed?

Report only problems that affect correctness or security. For each one give the
file and line, a concrete input that goes wrong, and the smallest fix. If there
are none, say so in one line. Do not comment on style.
