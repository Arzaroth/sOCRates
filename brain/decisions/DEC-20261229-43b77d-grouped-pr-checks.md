# DEC-20261229-43b77d Group PR checks into one workflow run

**Kind** Rule

**Status** active

**Who** The maintainer requested a single failure email for a PR update.

**When** 2026-12-29

**What** Enable grouped PR checks in the shared baseline. Run test, baseline and compare independently on open, update, reopen and ready for review. Keep push tests on main and the manual and weekly audits separate.

**Why** GitHub sends an Actions notification for each completed workflow run. One PR run preserves separate job results and leaves account notification preferences alone.

**Where** `.github/actions/pr-test/action.yml`, `.github/workflows/test.yml`, `.github/workflows/evidence.yml`, `.github/workflows/baseline.yml`, `.repo/baseline.json`

**Tests** Check the manifest with `.repo/stack.py`, lint the workflows and verify all three jobs share a run ID on the PR.

**Evidence** With separate workflows, the three checks had different run IDs. Only the comparison workflow used to run when a draft became ready. Running all jobs again keeps their results meaningful for that event.

**Revisit** If a check needs its own notification or cancellation policy, restore the split layout and the PR trigger on the Blood workflow together.
