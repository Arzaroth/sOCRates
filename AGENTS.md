# sOCRates

Read [the project brain](brain/BRAIN.md) and [the roadmap](ROADMAP.md). Keep real deployment settings, registration and credentials outside the public source repository. Open a topic PR against main, use the normal review slot and merge through GitHub after CI and review. See [review limits](.repo/reviewers.json). Check actual GitHub App enrollment before relying on hosted review.

Build on Linux x86-64-v3 with mise, Clang 16+, kcov, bubblewrap, Git, OpenSSL, zip and unzip. Keep application tests and fixtures in Blood. Shared repository checks also require Python 3. Run `mise run check` and `mise x -- .repo/test`. On committed changes run `BASE_REF=origin/main mise run gate`. Never use the production runner for PR code.

Keep the App key in the publisher. Fetch Git objects without checking out PRs. Reserve a review before starting OCR, preserve old ledgers and recheck eligibility before publishing. Keep the approved baseline pins independent from the files under review.

Record new rules in [decisions](brain/decisions/README.md) with `mise run decision new <slug>`. Append `--adr` for changes to boundaries, storage or public contracts. Update the [impact map](brain/impact.json) and affected pages. Production deployment, changes to credentials, version tags and releases require separate authorization.
