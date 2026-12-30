<img src="icon.png" alt="sOCRates owl" width="96">

# sOCRates

sOCRates is a GitHub App that reviews pull requests with Open Code Review (OCR) and compares Git revisions. The owl reports findings and leaves merge decisions to maintainers.

The publisher scans open pull requests every 60 seconds, starting at launch. It serializes scans and reads the repositories named in the [deployment configuration](#deployment-configuration). Drafts require an exact-head request. The worker reads public Git objects without checking out or running the proposed code.

Owners, members and collaborators are eligible automatically. For everyone else, including bots, post a standalone PR comment as the owner or a maintainer with write access.

```text
/socrates review <full 40-character head SHA>
```

Put this on its own line in the PR description to skip the model review. It costs no attempt.

```text
/socrates skip
```

The publisher recognizes the bot by its configured numeric user ID. Commands also accept `@socrates`, `@sOCRates` and the optional handles in `SOCRATES_MENTIONS`. Prefer the slash form to avoid sending notifications.

The publisher still runs the Git-only baseline check and sets `OCR / review` to `success` with "Skipped by the PR description". That is not a review result. Remove the line to make the current head eligible again. A review that already ran is still published. A review command for the exact head takes priority over a skip. Quoted, indented or inline text does not count.

A maintainer can use the review command on a draft. A general dispatch never overrides draft status. A new head needs a new approval. The controller checks again just before publishing one advisory PR comment as sOCRates. It skips a head with an existing matching report. It reports exclusions explicitly and rejects incomplete results. If publication fails, the runner retains the report for the next scan. Each PR gets at most two automatic OCR attempts across all heads and dispatches. The serialized publisher records each turn in persistent history before starting work. Failed attempts count. Publication retries reuse the cached result.

If the worker returns HTTP 502 on the first review for any reason except the token budget, the next eligible scan of the same head can spend the second and final attempt on the original scope. The publisher records the failed SHA in `worker_502` and consumes it when reserving turn two, before calling the worker. A second failure ends model work. A different head gets only Git evidence after an unpublished first attempt. A commit that runs out of token budget is never retried. The publisher records it in `budget_stop`, and a different head can use the second attempt for an initial review. Timeouts, other errors, missing history with an existing report, rewritten history and merge commits do not qualify.

The worker declines a range with more than 30 reviewable files before any model call. The limit is in [the worker](src/worker.blood) and counts the files OCR would review, not every changed file. Declining gives the reserved attempt back. The ledger records the head and base in `too_large`, so the PR is measured again after a new commit or a new base. The limit also applies to the final review, whose range still starts at the last published head.

The worker also declines a range that OCR would need more than about 600,000 tokens to review. It estimates 21,300 tokens per reviewable file plus 135 per changed line. The ledger and attempt are handled as for the file limit. The notice suggests a smaller PR. An estimate below the limit does not guarantee that a review finishes.

The worker adds `**/*.blood` to OCR's file selection for preview and review. Root and nested Blood files count toward the same 30-file limit as other languages. The smoke check uses a synthetic Blood diff.

Older ledgers only recorded attempted SHAs. An attempted SHA alone cannot establish a worker 502. Preserve the attempt count and leave unclassified failures spent.

The first review starts at the merge base. After a published first review, the final review covers only the previous published head through the new head. The reviewer gets fixed scope instructions from the worker. Treat all output as untrusted. Repository code is never checked out or executed. The worker keeps at most one finding per added line of a selected file, drops suggested patches and excludes low severity. The final pass keeps only high or greater severity and suppresses repeat findings. Verify prior issues separately. No automatic fixes, approvals, or merges.

## Reading a review

When a review does not run, the publisher posts the reason in one notice comment per PR and in the `OCR / review` status, which gets the `error` state. The notice says whether an attempt remains. It is not a review. It uses the `ocr-notice-v1` marker, so it never counts as a report for that head. A later successful review marks it as superseded. If GitHub rejects the notice, the ledger keeps it for the next scan.

| Notice | Cause |
| --- | --- |
| `N reviewable files, limit 30` | The range is too large. No attempt was used. |
| `About Nk tokens to review, limit 600k` | The range is too large for the token budget. No attempt was used. |
| `Token budget used up` | OCR stopped to stay within its token budget. The same commit is not retried. |
| `Only N of M files completed` | OCR stopped early for another reason. |
| `The model backend did not respond` | OCR received no tokens. Check `remuda-serve.service`. |
| `The review ran out of time` | OCR passed the worker's nine-minute limit. |
| `The branch was rebased or merged` | The final review has no safe range. No attempt was used. A later head qualifies if it still contains the last reviewed commit, with no merge commits after it. |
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

Repositories without an override retain the pins from Arzaroth/skills commit
`2e207b3fe190bd189bc368709a949a64b9ffa513`. The `standard` and `grouped` profiles use
`e81d8744efffed95d2347619ccab25a4abc94963`. Review the template diff and tests in that
repository first. From a clean checkout of the approved commit generate a
fresh copy with `python3 -B skills/new-repo/scripts/baseline.py <empty-directory> --apply`.
For `grouped`, provide the project test action at `.github/actions/pr-test/action.yml` and add `--group-pr-checks`.
For every path in the generated manifest and the manifest itself, record the
Git blob ID from `git hash-object --no-filters <file>` and the executable mode.
Compare the pins with `git ls-tree HEAD -- <paths>` on every target branch.
Deploy the independently reviewed pins before publishing those branches.
Never derive the approved values from a pull request being checked.

## Deployment configuration

Copy [deployment.env.example](deployment.env.example) to a private file outside the checkout. All example values are synthetic. Replace them before use and restrict permissions to the service account. Keep the GitHub App signing key in the ignored `publisher/app.pem` file with mode 0600. The environment file contains no signing key or provider credentials.

| Settings | Use |
| --- | --- |
| `SOCRATES_OWNER`, `SOCRATES_REPOSITORIES` | Owner login and comma-separated repository names without spaces. Install the App on each selected repository. Use a separate state directory per owner. |
| `SOCRATES_BASELINES` | Optional publisher-only list such as `demo=grouped,sample=standard`. Use the exact configured repository names. Duplicate, unknown or out-of-scope entries stop the scan. |
| `SOCRATES_APP_ID`, `SOCRATES_INSTALLATION_ID`, `SOCRATES_BOT_ID` | Positive numeric IDs for the App, its installation and its bot user. |
| `SOCRATES_MENTIONS` | Optional comma-separated command handles without the @ prefix. |
| `SOCRATES_CODEX_LOGIN`, `SOCRATES_CODEX_MODEL` | Primary Remuda profile name and model ID without a provider prefix. |
| `SOCRATES_CLAUDE_LOGIN`, `SOCRATES_CLAUDE_MODEL` | Profile name and model ID for the optional fallback, without a provider prefix. |

Only the publisher reads the App key and requests short-lived installation tokens. Grant Actions read, pull requests write and statuses write. The worker receives only the owner and repository list from Compose. It has a separate scoped key for the local Remuda proxy. Keep its configuration and socket under the ignored `private/` directory. No container mounts the host Docker socket.

## Operations

Export the settings in the service environment for host commands. For Compose, pass the private file with `docker compose --env-file "$SOCRATES_ENV_FILE"`. Set `SOCRATES_ENV_FILE` to its absolute path. Validate the rendered configuration with `config --quiet` to avoid printing deployment values. Sign in to the configured provider profiles and run `bin/socrates configure` once to initialize scoped routing. It refuses to overwrite an existing setup.

The publisher and worker run without a GitHub Actions runner. For optional manual dispatch, install the [workflow template](deploy/dispatch.yml) in a separate private control repository, set its `DISPATCH_RUNNER` variable to a dedicated runner label and enable the Compose `dispatch` profile. Keep the runner registration, volume and socket private. Never register a deployment runner on the public source repository.

## Temporary Claude fallback

Install the [timer template](systemd/ocr-fallback-off@.timer) and its [service](systemd/ocr-fallback-off.service) in the service user's unit directory. Set `FALLBACK_DEADLINE` to a future systemd calendar timestamp including the time zone. Enable the timer before enabling fallback.

```sh
timer=$(systemd-escape --template=ocr-fallback-off@.timer "$FALLBACK_DEADLINE")
systemctl --user enable --now "$timer"
bin/socrates fallback on
```

The primary model stays first. Use `bin/socrates fallback off` to end fallback early. The timer also handles a missed deadline when the host resumes.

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

The project uses Blood 0.0.28. Build on a Linux x86-64-v3 machine with mise and Clang 16 or newer. The [toolchain pin](.mise.toml) sets the binary target to x86-64 for compatibility with the production host. The App uses OpenSSL for signing and curl for HTTPS.

Install kcov, bubblewrap, Git, OpenSSL, zip and unzip for the tests. The shared repository checks also require Python 3. The integration suite needs unprivileged user namespaces and ptrace for a child process. It runs in a private network namespace with a new test key, simulated endpoints and real local Git repositories.

```sh
mise install
mise run check
mise x -- .repo/test
BASE_REF=origin/main mise run gate
```

The check builds `target/socrates`. The test task builds the Vue dashboard and runs the [Blood unit tests](src/policy_tests.blood), builds a separate application binary with debug symbols and runs the [Blood integration suite](testkit/integration.blood) with [compiled fixtures](testkit/fixture.blood). The suite checks kcov's line counts against a 98% floor for the application. Python remains in the shared repository checks and the [PR evidence adapter](.repo/scenario.py), which also handles pre-Blood comparison bases. Run the gate on committed changes with a fetched target. See the [project brain](brain/BRAIN.md), [roadmap](ROADMAP.md) and [changelog](CHANGELOG.md).

### PR notifications

One [PR checks run](.github/workflows/evidence.yml) starts independent `test`, `baseline` and `compare` jobs. GitHub sends one Actions result per run to subscribers. A new commit cancels the previous run. Marking a draft ready reruns all three checks. Pushes to main reuse the [Blood test action](.github/actions/pr-test/action.yml), and weekly and manual audits still run separately.

The baseline manifest remembers `--group-pr-checks`. Use a version of new-repo that supports this option when syncing.

### Continuous integration

Public changes run on GitHub-hosted runners. Keep the repository's `PRIVATE_RUNNER` variable unset. Private installations may configure that variable with a JSON array of labels for isolated single-job runners. Never use a production dispatch runner for CI.

## Updating

A source change does not deploy the service. Back up the current state and deployment configuration, stop the publisher when idle and install the verified binary at `bin/socrates` with the matching Compose file and launcher. Preserve the App key, routing credentials and latest review history. Validate the environment, start the services and verify the first scan. For rollback, restore the previous binaries and deployment files against the latest ledger. Running two publishers or restoring an older ledger can spend review attempts twice.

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
