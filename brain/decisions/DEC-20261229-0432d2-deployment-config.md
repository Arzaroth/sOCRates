# DEC-20261229-0432d2 Separate deployment settings from public source

**Kind** ADR

**Status** active

**Who** The maintainer requested a public source tree without installation-specific information.

**When** 2026-12-29

**What** Set repository scope, numeric identities, optional mention aliases and model selection through the environment. Pass the worker only its owner and repository scope. Keep the signing key in a publisher-only file. Use hosted CI for public changes and keep manual dispatch on private infrastructure.

**Why** Changing deployments should require neither rebuilding the executable nor committing private settings. A public workflow must never have access to the publisher.

**Where** `deployment.env.example`, `compose.yaml`, `src/config.blood`, `src/main.blood`, `src/github.blood`, `src/controller.blood`, `src/policy.blood`, `src/publish.blood`, `src/comparison.blood`, `src/worker.blood`, `src/routing.blood`, `tests/run`, `deploy/dispatch.yml`, `.github/workflows/*.yml`, `systemd/ocr-fallback-off@.timer`, `AGENTS.md`, `brain/impact.json`

**Tests** `src/policy_tests.blood` rejects unsafe path components and missing identities. `testkit/integration.blood` checks startup, account routing and commands with synthetic settings. `testkit/fixture.blood` checks token scope and installation selection.

**Evidence** Repository variables can select a runner, but contributor-controlled workflow changes can also request one. The public repository requires no self-hosted registrations.

**Revisit** Recheck isolation before supporting multiple owners in one process or allowing a private Git transport.

**Alternatives** Compiled defaults would let a missing setting direct a new installation to another owner's repositories.

**Consequences** Configure each deployment before starting it. Maintain separate state directories per owner so review records never cross installations.
