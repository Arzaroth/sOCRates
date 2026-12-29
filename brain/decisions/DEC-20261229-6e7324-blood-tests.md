# DEC-20261229-6e7324 Run application tests in Blood

**Kind** Rule

**Status** active

**Who** The maintainer requested Blood for the tests as well as the runtime.

**When** 2026-12-29

**What** Compile the integration driver, CLI fixtures and measured workload as separate Blood entry points. Run the application and fixtures in a private network namespace. The driver reads kcov's raw line counts and enforces 98% across the application. Keep Python in the shared repository automation and its PR evidence adapter.

**Why** The integration suite should exercise the shipped service boundaries without a second test language. Running a real Git executable against a temporary repository preserves binary output and commit ancestry. The separate harness stays outside the application coverage denominator.

**Where** `testkit/*.blood`, `tests/run`, `.repo/test`, `.github/workflows/test.yml`, `.repo/scenario.py`

**Tests** `src/policy_tests.blood` checks the decision rules. `testkit/integration.blood` checks coverage boundaries and replays the service with `testkit/fixture.blood`. The PR evidence adapter runs `testkit/measure.blood` on Blood revisions.

**Evidence** The original integration assertions passed against the compiled fixtures before their replacement. The parent revision of PR 11 predates Blood and still requires its historical Python implementation for the paired measurement.

**Revisit** When every supported comparison base has the Blood implementation, retire the Python baseline invocation from the adapter.
