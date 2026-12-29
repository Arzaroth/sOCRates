# DEC-20261229-103fc1 Blood review

**Kind** Rule

**Status** active

**Who** The maintainer requested review coverage for Blood.

**When** 2026-12-29

**What** Give OCR an additive `**/*.blood` include pattern for every preview and review. Keep the rule in the worker's temporary directory outside the repository.

**Why** OCR excludes Blood by default. Preview and review must agree on which files count toward the limit and which findings can be published.

**Where** `src/worker.blood`, `testkit/fixture.blood`, `testkit/integration.blood`

**Tests** `testkit/fixture.blood` checks the rule on both invocations. The smoke test in `testkit/integration.blood` accepts a finding on an added line in a synthetic Blood file.

**Evidence** OCR 1.14.14 and 1.15.5 selected root and nested Blood files with the rule. The default preview reported `unsupported_ext`.

**Revisit** When OCR supports Blood by default, compare its selection with this rule before removing the override.
