# DEC-20261229-f7b794 Repository baselines

**Kind** Rule

**Status** active

**Who** The maintainer requested self-review alongside the existing repositories.

**When** 2026-12-29

**What** Select the approved workflow and manifest pins together by repository using publisher configuration. Preserve the existing pins when no override is set.

**Why** Projects upgrade shared workflows independently. Accepting any known layout would let a proposed change silently switch layouts.

**Where** `src/pins.blood`, `src/config.blood`, `src/github.blood`, `compose.yaml`, `deployment.env.example`

**Tests** `src/policy_tests.blood` checks profile isolation and rejects invalid settings. `tests/run` sets synthetic profiles for `testkit/integration.blood` to exercise matching and changed objects through the publisher.

**Evidence** Regenerated standard and grouped files from Arzaroth/skills commit `e81d8744efffed95d2347619ccab25a4abc94963`. Only the two workflows and the manifest differ from the original pins.

**Revisit** Retire a profile when no configured repository uses it.
