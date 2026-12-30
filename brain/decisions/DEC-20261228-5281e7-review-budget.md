# DEC-20261228-5281e7 Reserve at most two attempts per pull request

**Kind** Rule

**Status** superseded

**Who** The implementing agent recorded the migration under the maintainer's Blood and new-repo request.

**When** 2026-12-28

**What** Keep the 30-file preview limit, the 540,000 and 270,000 token budgets, and one same-head retry after an initial worker 502. A higher file count restores the attempt. Preserve all earlier bot commands.

**Why** The per-PR cap bounds cost across pushes. Preserving the old ledger makes it effective across the migration.

**Where** `src/policy.blood#plan`, `src/controller.blood#obtain`, `src/worker.blood#review`, `src/github.blood#eligible`

**Tests** `src/policy_tests.blood` checks the cap. `testkit/integration.blood` replays retries, over-limit previews and publication failures.

**Evidence** The pre-migration controller and worker at 442c059 enforce the limits. The original implementation dates from December 2026. Individual historical decision owners are unknown.

**Revisit** Revisit with an explicit review policy change.
