# DEC-20261229-b68e3f Dashboard

**Kind** ADR

**Status** active

**Who** The maintainer requested a compact dashboard coordinated with Mergeval and approved revision-specific links.

**When** 2026-12-29

**What** Serve a read-only Vue 3 dashboard with TypeScript, Vite, pnpm and CSS. Project selected fields to atomic JSON snapshots from Blood. Build GitHub links from the owner recorded by the publisher. Use a separate Caddy container and independent origins.

**Why** The maintainer needs review coverage across repositories while the GitHub App key and private ledger stay isolated.

**Where** `src/dashboard.blood`, `src/controller.blood`, `src/github.blood`, `deploy/service`, `deploy/Caddyfile`, `compose.dashboard.yaml`, `web/**`, `.mise.toml`, `.gitignore`.

**Tests** `testkit/integration.blood`, `tests/run`, `.repo/test`, `.github/workflows/test.yml`.

**Evidence** The isolated suite exercises review history, oversized ranges, retry states, redaction and snapshot write failures. The static server serves exact revision routes and returns 404 for absent data.

**Revisit** Reassess storage if the archive needs more than 100 past revisions. Coordinate a shared frontend package separately.

**Alternatives** A dashboard API would require a new runtime trust boundary. A shared database would couple independent services.

**Consequences** Observation is eventually consistent. Each origin handles its own access. A missing head stays unavailable. No dashboard state can authorize a review or merge.
