# DEC-20261230-68686c Decline oversized reviews before spending an attempt

**Kind** Rule

**Status** active

**Supersedes** DEC-20261228-5281e7

**Who** The maintainer chose to decline large pull requests and ask for smaller ones.

**When** 2026-12-30

**What** Reserve at most two attempts per pull request. Keep the 30-file preview limit and the 540,000 and 270,000 token budgets. Decline a range estimated above 750,000 tokens and restore the attempt. Never retry a commit that ran out of budget. A different commit can use the remaining attempt. Retry the same head once after any other initial worker 502. Restore the attempt when a rebase or merge blocks the follow-up. Preserve all earlier bot commands.

**Why** The cap bounds cost across pushes. A file count alone let through changes that could not finish within the budget, and a retry of the same commit stopped at the same file. A smaller change can finish.

**Where** `src/policy.blood#plan`, `src/policy.blood#estimate`, `src/controller.blood#obtain`, `src/worker.blood#review`, `src/report.blood#advice`, `src/publish.blood#decline`, `src/github.blood#eligible`, `web/src/Inspector.vue`

**Tests** `src/policy_tests.blood` checks the cap, estimate and notice text. `testkit/integration.blood` replays retries, budget stops, declined ranges and publication failures with `testkit/fixture.blood`.

**Evidence** The estimate follows OCR 1.14.14, which charges eight passes over each file's diff and prompt. Diffs averaged 61 bytes per changed line, about 135 tokens over those passes. Of 141 model runs since 2026-12-18, all 114 that completed were estimated at 565,350 tokens or less. Three first reviews ran out of budget, at estimates of 626,000 and above. Each repeated its file count on retry. OCR 1.14.17 keeps the formula but makes planning optional. On the same three changes it completed the first two, using 435,000 and 575,000 tokens against estimates of 626,000 and 847,000, and again stopped on the third at 1,001,000. Use near 70% of the estimate puts the 540,000 budget at about 780,000 estimated. The estimate did not separate follow-ups that passed from the one that failed, so they have no lower limit.

**Revisit** Recalibrate after an OCR upgrade or a change of model or budget.
