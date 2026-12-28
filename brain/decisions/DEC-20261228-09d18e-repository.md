# DEC-20261228-09d18e Check the managed baseline and compiled line coverage

**Kind** Rule

**Status** active

**Who** The implementing agent recorded the migration under the maintainer's Blood and new-repo request.

**When** 2026-12-28

**What** Keep the shared repository checks on disposable runners. Run the Blood integration suite with a 98% whole-program line floor. Python is limited to repository automation and tests.

**Why** The previous repository had no standard gate. Running fixtures with network isolation keeps PR code away from the production App and its private runner.

**Where** `.repo/*`, `mise-tasks/*`, `.github/workflows/baseline.yml`, `.github/workflows/evidence.yml`, `.github/workflows/test.yml`, `.gitattributes`, `.gitignore`

**Tests** `.repo/test` runs `tests/run` with the compiled program and temporary fixtures in `tests/*.py`. `.repo/lint` checks compilation. `.repo/scenario.py` compares the same patch on both revisions.

**Evidence** The maintainer requested new-repo. Its local configuration sets the coverage floor. Blood rejects symlinks in a package, so the two agent skill aliases use Markdown links.

**Revisit** Recheck the coverage backend when the compiler gains source coverage.
