# DEC-20261228-74f0bf Separate publication and untrusted review workloads

**Kind** ADR

**Status** active

**Who** The implementing agent recorded the migration under the maintainer's Blood and new-repo request.

**When** 2026-12-28

**What** Keep the App key and ledger on the publisher. Use a disposable worker home and a local proxy to the scoped Remuda alias. Serialize scans with flock. Host routing changes require an exclusive lock.

**Why** The worker reads untrusted data. Separating credentials and network access limits the impact of a failed review.

**Where** `compose.yaml`, `Dockerfile`, `.dockerignore`, `deploy/service`, `systemd/*`, `.github/workflows/ocr.yml`, `.github/actionlint.yaml`, `src/routing.blood`, `src/io.blood`

**Tests** `testkit/integration.blood` exercises synthetic repositories, signature generation, stale metadata and reversible fallback. `tests/run` denies external networking.

**Evidence** The private runner and proxy predate the rewrite. The new launcher uses socat with the same socket paths.

**Revisit** Revalidate the deployment on any host or runner image change.

**Alternatives** A single process with both credentials would reduce deployment work but grant the worker publication access.

**Consequences** Build the binary separately and mount it in all three services. Preserve the runner volume and the existing state directory.
