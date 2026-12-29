<img src="icon.png" alt="sOCRates owl" width="96">

# sOCRates

sOCRates is a private GitHub App that reviews pull requests with Open Code Review (OCR) and compares Git revisions. The owl reports findings and leaves merge decisions to maintainers.

The isolated publisher on the deployment host starts a scan immediately and waits 60 seconds between scans. The private Actions runner can request an extra scan through a local Unix socket. Scans are serialized, so long reviews can delay the next scan. No public webhook or GitHub cron is required. Each scan reads the open PRs, excluding drafts from automatic model review, for the configured repositories in [the policy](src/policy.blood). A PR that closes before a scan is skipped. Rapid pushes can collapse into a single review of the newest head.

Owners, members and collaborators are eligible automatically. For everyone else, including bots, post a standalone PR comment as the owner or a maintainer with write access.

```text
/socrates review <full 40-character head SHA>
```

Put this on its own line in the PR description to skip the model review. It costs no attempt.

```text
/socrates skip
```

The [sOCRates Review GitHub App](https://github.com/apps/example-reviewer) publishes as `example-reviewer[bot]`. Both commands also accept `@example-reviewer` or the previous `@example-legacy` in place of `/socrates`. Prefer the slash form to avoid notifying unrelated accounts.

The publisher still runs the Git-only baseline check and sets `OCR / review` to `success` with "Skipped by the PR description". That is not a review result. Remove the line to make the current head eligible again. A review that already ran is still published. A review command for the exact head takes priority over a skip. Quoted, indented or inline text does not count.

A maintainer can use the review command on a draft. A general dispatch never overrides draft status. A new head needs a new approval. The controller checks again just before publishing one advisory PR comment as sOCRates. It skips a head with an existing matching report. It reports exclusions explicitly and rejects incomplete results. If publication fails, the runner retains the report for the next scan. Each PR gets at most two automatic OCR attempts across all heads and dispatches. The serialized publisher records each turn in persistent history before starting work. Failed attempts count. Publication retries reuse the cached result.

If the worker returns HTTP 502 on the first review, the next eligible scan of the same head can spend the second and final attempt on the original scope. The publisher records the failed SHA in `worker_502` and consumes it when reserving turn two, before calling the worker. A second failure ends model work. A different head gets only Git evidence after an unpublished first attempt. Timeouts, other errors, missing history with an existing report, rewritten history and merge commits do not qualify.

The worker declines a range with more than 30 reviewable files before any model call. The limit is in [the worker](src/worker.blood) and counts the files OCR would review, not every changed file. Declining gives the reserved attempt back. The ledger records the head and base in `too_large`, so the PR is measured again after a new commit or a new base. The limit also applies to the final review, whose range still starts at the last published head.

Older ledgers only recorded attempted SHAs. An attempted SHA alone cannot establish a worker 502. Preserve the attempt count and leave unclassified failures spent.

The first review starts at the merge base. After a published first review, the final review covers only the previous published head through the new head. The reviewer gets fixed scope instructions from the worker. Treat all output as untrusted. Repository code is never checked out or executed. The worker keeps at most one finding per added line of a selected file, drops suggested patches and excludes low severity. The final pass keeps only high or greater severity and suppresses repeat findings. Verify prior issues separately. No automatic fixes, approvals, or merges.

## Reading a review

When a review does not run, the publisher posts the reason in one notice comment per PR and in the `OCR / review` status, which gets the `error` state. The notice says whether an attempt remains. It is not a review. It uses the `ocr-notice-v1` marker, so it never counts as a report for that head. A later successful review marks it as superseded. If GitHub rejects the notice, the ledger keeps it for the next scan.

| Notice | Cause |
| --- | --- |
| `N reviewable files, limit 30` | The range is too large. No attempt was used. |
| `Token budget used up` | OCR reached its token budget before finishing every file. |
| `Only N of M files completed` | OCR stopped early for another reason. |
| `The model backend did not respond` | OCR received no tokens. Check `remuda-serve.service`. |
| `The review ran out of time` | OCR passed the worker's nine-minute limit. |
| `The branch was rebased or merged` | The final review has no safe range. The attempt stays spent. |
| `The review worker failed` | Anything else. Check the worker logs. |

The publisher updates one PR summary and one `ocr-review` HTML artifact associated with the reviewed commit. Enable Pull Request Artifacts in GitHub Feature Preview to see it. Reviewers without the preview can use the summary and inline discussions. A GitHub rejection of the artifact or inline locations falls back to the comment.

New findings on added lines get a single COMMENT review with up to 20 threads. No fix is applied. Recurrence uses path, category and affected code or text. The last 30 review summaries are kept locally. A delta cannot establish that an earlier finding is resolved. Confirm any fix against the code and tests before resolving it.

The `OCR / review` status describes successful publication or a review error. It is advisory. Read the finding count, exclusions and verification section before making a merge decision. CI results are a snapshot. Brain checks compare mapped paths on the base and head and flag pages for review.

OCR runs on Git objects with a 540,000 token initial budget and a 270,000 token follow-up budget. It checks the budget between model rounds. Incomplete runs log the reason, token count, budget and coverage counts without printing source snippets or model output. Only the initial review makes a separate Codex call. It receives bounded excerpts from up to 40 reviewable files and up to 15 findings. Impact, confidence and execution steps are model assessments. The import map uses module names. Neither represents execution traces. A missing assessment leaves the original findings available.

## Independent baseline check

For new eligible heads, `OCR / baseline` compares the Git object IDs and modes
of every managed file and the generated manifest against the private pins in
[the independent pins](src/pins.blood). The worker reads the head tree without checking it out.
A missing or changed file fails this status even if the PR edits its own
manifest or reports passing CI. The publisher posts the status after a fresh eligibility check.
After the cap, new eligible heads still get a Git-only baseline check.
Those heads get no OCR review status or implied approval. A missing status is unverified.

When a model attempt ends without a report and no model retry is due, the
next scan of that eligible head requests only the Git baseline. This also
covers attempts recorded before this recovery was deployed. The publisher
rechecks the head, base and eligibility before posting. It records the head
after GitHub accepts the status, including a failed comparison. A transport
error leaves the baseline pending. Recovery preserves the review error,
notice and attempt count.

Before merging, require this status on the reviewed head alongside actual CI.
It verifies managed files only. It does not execute scans or configure branch
protection on the GitHub mirror or Forgejo origin. Review other policy inputs
and workflow changes directly.

The current pins come from Arzaroth/skills commit
`2e207b3fe190bd189bc368709a949a64b9ffa513`. Review the template diff and tests in that
repository first. From a clean checkout of the approved commit generate a
fresh copy with `python3 -B skills/new-repo/scripts/baseline.py <empty-directory> --apply`.
For every path in the generated manifest and the manifest itself, record the
Git blob ID from `git hash-object --no-filters <file>` and the executable mode.
Compare the pins with `git ls-tree HEAD -- <paths>` on every target branch.
Deploy the independently reviewed pins before publishing those branches.
Never derive the approved values from a pull request being checked.

## Boundaries

Keep deployment workflows and runners in a separate private repository.

Only the publisher mounts `publisher/app.pem` (0600). The configured review App signs short-lived JWTs and obtains installation tokens restricted to the enrolled repositories, Actions read, pull requests write and statuses write. There is no personal-token fallback. A 2026-12-18 maintainer request separated bot activity from the owner's history. The controller recognizes older owner reports to avoid duplicate reviews. It identifies bot-owned comments by the permanent numeric bot user ID, even across app renames. Rotate the key in GitHub App settings, replace it privately, recreate the publisher and verify the installation inventory before deleting the old key.

The controller sends only the repo and commit IDs to the worker. The worker fetches public Git objects into disposable memory-backed storage and leaves the working tree empty. It never installs dependencies, runs project tests or loads PR workflows. The worker has no GitHub credentials. No container mounts the Docker socket. No container ports are published.

The worker uses a private socket to reach the host's loopback Remuda listener. Its key permits only the `ocr` alias, bound to the configured provider profile and model. Claude is a separate CLI login, used for reviews only while the temporary fallback below is on. The host TokenGauge daemon reads Remuda's request log from the default store and synchronizes usage with the fleet.

## Operations

Keep the deployment directory and Compose project name stable so the service reuses its registration, sockets and review history. The `OCR / review` and `OCR / baseline` status contexts, artifact names and comment markers remain stable for downstream consumers.

Run the following on the host as the service user.

```sh
cd ~/ocr-runner
docker compose ps
docker compose logs --tail 20 publisher worker
systemctl --user is-active tokengauge.service remuda-serve.service remuda-refresh.timer ocr-proxy.socket
remuda doctor
tokengauge --sync-status
```

Use the **sOCRates** workflow's **Run workflow** button. Leave smoke unchecked for a normal scan. Checking it reviews a deliberately broken addition function through the paid route and posts nothing. Check the Actions summary and verify that proxy usage increased once in the fleet.

Use a host with compatible binaries and persistent user services.

## Temporary Claude fallback

Remuda skips the Codex account while its usage window is exhausted. With no other target it refuses the review, and the notice reads `The model backend did not respond`. `bin/socrates fallback on` adds the secondary Claude login and `claude/example-secondary` as the second target. Codex stays first. Choose a local deadline before enabling the fallback.

`ocr-fallback-off.timer` runs `bin/socrates fallback off` on 2030-01-01 at 00:00 UTC, or at the next start if the host was down. It retries every minute until it succeeds. Enable the timer before turning the fallback on:

```sh
systemctl --user enable --now ocr-fallback-off.timer
~/ocr-runner/bin/socrates fallback on
```

Run `bin/socrates fallback off` to end it earlier. Remuda reads the rules on every request, so neither command needs a restart. `bin/socrates configure` never enables the fallback.

## Private review dashboard

The optional dashboard lists open PRs, retains up to 100 archived revisions and shows publisher health. Search by repository, PR number or commit. Choose a revision to see the review trail, the two-attempt budget and the independent managed-file comparison. A matching baseline alone says nothing about model coverage. Follow GitHub links to verify the report and status before merging.

Build the static files on the build machine with the pinned Node and pnpm versions.

```sh
mise x -- pnpm --dir web install --frozen-lockfile
mise x -- pnpm --dir web build
docker compose -f compose.yaml -f compose.dashboard.yaml config --quiet
```

For a separately authorized deployment, include `web/dist/`, [the overlay](compose.dashboard.yaml) and [the Caddy configuration](deploy/Caddyfile) alongside the updated service and binary. Create `dashboard/` with mode 0700 owned by container UID and GID 1000, accounting for namespace mapping under rootless Docker. Both containers use that identity. Set `MERGEVAL_ORIGIN` to the private HTTPS origin in deployment configuration to enable cross-links. Leave it unset to hide them.

Include both Compose files in order for service operations. The overlay binds Caddy to `127.0.0.1:8318` by default. Override the host port with `DASHBOARD_PORT`. Use a private SSH tunnel or an authenticated reverse proxy. Caddy has no built-in sign-in here. The default Compose configuration leaves the dashboard off.

The feed becomes available on the first scan. If the screen reports stale data, check publisher logs, directory permissions and the scan times on Health. Removing the overlay and recreating the publisher disables exports without changing review history. See [the dashboard contract](brain/features/dashboard.md).

## Building and testing

The runtime is Blood 0.0.25. Build on a Linux x86-64-v3 machine with mise and Clang 16 or newer. The [toolchain pin](.mise.toml) sets the binary target to x86-64 for compatibility with the production host. The App uses OpenSSL for signing and curl for HTTPS.

Install kcov, bubblewrap, Git, OpenSSL, zip and unzip for the tests. The shared repository checks also require Python 3. The integration suite needs unprivileged user namespaces and ptrace for a child process. It runs in a private network namespace with a new test key, simulated endpoints and real local Git repositories.

```sh
mise install
mise run check
mise x -- .repo/test
BASE_REF=origin/main mise run gate
```

The check builds `target/socrates`. The test task builds the Vue dashboard and runs the [Blood unit tests](src/policy_tests.blood), builds a separate application binary with debug symbols and runs the [Blood integration suite](testkit/integration.blood) with [compiled fixtures](testkit/fixture.blood). The suite checks kcov's line counts against a 98% floor for the application. Python remains in the shared repository checks and the [PR evidence adapter](.repo/scenario.py), which also handles pre-Blood comparison bases. Run the gate on committed changes with a fetched target. See the [project brain](brain/BRAIN.md), [roadmap](ROADMAP.md) and [changelog](CHANGELOG.md).

### Dedicated CI runner

The private repository routes tests, comparison and baseline jobs through the Actions variable `PRIVATE_RUNNER` set to `["self-hosted","isolated-build"]`. The host starts a fresh Ubuntu 24.04 VM for each job with a repository-scoped just-in-time registration. The VM has four CPUs, 8 GiB of RAM and a disposable disk. It has no host mounts, Docker socket, publisher socket or App key. The guest uses Docker Compose only to validate configuration.

The runner image supplies the test dependencies above, GNU time, build tools and the Compose plugin. Build kcov 43 from the verified source used by the [test workflow](.github/workflows/test.yml). The shared workflows install their tools with mise. Keep the host awake while jobs are queued. Check `systemctl --user status isolated-build.service` on the CI host and the runner list in repository settings if jobs stop starting.

Keep fork workflows off. Before changing visibility, move production dispatch out of this repository, detach both runner types and delete `PRIVATE_RUNNER`. Removing the variable restores hosted CI. A workflow condition alone cannot prevent a proposed workflow edit from targeting a registered runner.

## Updating

A push updates workflows only. For an authorized cutover, wait for the private runner to be idle and the current scan to finish. Stop the publisher first. Back up the existing deployment and state with owner-only permissions. Preserve the runner volume, App key, Remuda configuration, `bin/ocr` and all of `state/.ocr-pending`. Never run two publishers against the same state.

Install the verified binary at `~/ocr-runner/bin/socrates`, plus `deploy/service`, `compose.yaml`, `Dockerfile` and `.dockerignore` under the same project root. Keep executables readable by both container users, the host root, state and publisher directories at 0700, the App key at 0600 and the dispatch directory at 0711. Install changed user units from `systemd/` into `~/.config/systemd/user/` and reload the user manager.

Run `docker compose up -d --build --force-recreate` and verify the first scan, runner registration and a manual dispatch. The workflow requires the new binary and launcher. For rollback, stop the publisher, restore the previous service files and workflow, and restart against the latest ledger. Restoring an older ledger can spend an attempt twice.

Keep registration and credentials on the deployment host.

To pause scans, stop the publisher container. Disabling the Actions workflow only disables manual dispatch. To stop access to the model immediately, stop the worker and revoke its scoped key in Remuda.

## Comparison evidence

The report compares the actual reviewed revisions, including the limited
range of a follow-up. It embeds changed PNGs from Git without launching apps,
running PR code or contacting external image hosts. Keep screenshots at stable
paths across revisions. It considers eight paths and up to 480,000 bytes of PNG
data total, with at most 16 megapixels per image. Changed file sizes are a
sample, independent of application or CI performance.

For measured application data, commit comparable measurements under the same
labels in both revisions of `.github/ocr/benchmarks.json`, for example
`{"startup (ms)":42,"throughput (ops/s)":1200}`. Units are ms, s, bytes, MB or
ops/s. Use the same hardware, workload and sampling policy. Reports identify
these as repository-supplied data. CI timing pairs use unique successful jobs
by app and name at publication. Missing measurements stay absent. The report
shows inferred imports, workflow references and affected documentation.

After the model cap, Git-only results can update a separate `ocr-evidence`
artifact for the new head. This leaves the last AI review at its own commit.
For an owner-authored same-repo draft, an operator can request the independent
baseline and comparison without creating a review or changing its budget.

```sh
docker compose exec -T publisher /opt/ocr/socrates draft-evidence REPO NUMBER FULL_SHA
```

This command rechecks the owner, draft state, base and head. Use it again
after CI if no job pairs were available at first publication. The automatic
scanner skips draft model reviews unless a maintainer requests that exact head.

## Paired CI measurements

On 2026-12-18 the maintainer requested automatic PR evidence. Disposable
GitHub runners handle screenshots and timing. For trusted same-repo PRs,
including drafts, the publisher looks for the exact base and head in the
artifact name and JSON, checks run provenance and the archive digest, then
renders bounded data into ci-comparison. It never extracts files or runs
uploaded code. The PR controls the measurements, so these are advisory.
Comparison failures are independent of OCR attempts. The publisher leaves
untrusted forks with their Actions report only.
