# Review lifecycle

The [configured owner and repositories](../../src/config.blood) bound Git fetches, token grants, publication and artifact provenance. The publisher accepts trusted human authors or an exact-head maintainer command. It ignores draft PRs unless an authorized command names that head. A skip line leaves the independent baseline active. An approved command takes precedence over a skip.

A PR gets at most two model attempts. A worker 502 on the first attempt can use the second attempt on that same head. After a budget stop only a different head can use it. A published initial review permits one stricter delta on a linear descendant. A range that crosses a merge or a rebase gets Git evidence only and restores the reservation. So does a preview over 30 files or an estimate above 600,000 tokens, under the [size limit](../decisions/DEC-20261230-68686c-review-size-limit.md). Old histories, missing history with a public marker, unpublished results and skipped heads each have their own recovery path.

The publisher checks the current base, head and eligibility before posting. A cached result survives publication failure. New findings get at most 20 inline discussions. The summary remains available if GitHub rejects the artifact. The independent Git check uses reviewed object IDs and modes. The paired CI artifact has separate provenance, size, digest and image checks.

The [dashboard](dashboard.md) reads a separate snapshot. Publishing and attempt reservation never depend on dashboard state. Unavailable revisions, skips, empty ranges and independent baseline checks remain separate from model results.

The [worker](../../src/worker.blood) supplies the same [Blood include rule](../decisions/DEC-20261229-103fc1-blood-review.md) to OCR preview and review. It writes the rule outside the Git repository. Blood files count toward the 30-file limit alongside other languages.

The [publisher's configured baseline](../decisions/DEC-20261229-f7b794-repository-baselines.md) selects one set of approved Git objects for each repository. The worker reports the observed objects. A PR cannot pick its own profile.

The [PR comparison](../../.repo/scenario.py) builds both Blood revisions with the same compiler. If the runner has no Blood executable on its search path, the comparison downloads the Linux x86-64 archive and checks its SHA-256 digest. Update the version and digest together with the [mise pin](../../.mise.toml).

## Sources

[Policy](../../src/policy.blood), [ledger](../../src/controller.blood), [pins](../../src/pins.blood), [reports](../../src/report.blood), [publisher](../../src/publish.blood), [comparisons](../../src/comparison.blood), [replay tests](../../testkit/integration.blood).
