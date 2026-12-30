# Review dashboard

The publisher atomically replaces `reviews.json` at scan start, before model work and at scan completion. Active reviews show elapsed time. The worker reports file counts after completion. Published history can predate the dashboard, so some counts and comparisons stay unknown. A baseline label reflects a local Git comparison. GitHub remains authoritative for status acceptance.

`Too large` covers both the file limit and the token estimate. A follow-up blocked by a rebase or merge used no attempt, so it shows `Baseline only`. A budget stop used one and shows `Failed`.

Each row identifies a GitHub base repository ID, PR number and full head SHA. A row includes the configured owner, repository name, clipped title, base SHA, scan times, attempt and report SHAs, counts and outcome flags. The snapshot keeps open rows and up to 100 prior revisions, including closed PRs. Failed repository scans preserve previous observations and identify unavailable repositories. It excludes raw reports, credentials, PR bodies, code and logs.

Use `/reviews/{repo_id}/{pr_number}/{full_head_sha}` to select an exact revision. Mergeval uses the same keys under `/merges/` on its own origin. Missing revisions show an unavailable state. The browser never substitutes a newer head. Both dashboards are advisory. Each service retains its own data and permissions.

The launcher writes `heartbeat.json` every 30 seconds, independent of long reviews. The UI refreshes every five seconds during scans and every 30 seconds while idle. Failed reads keep the last valid snapshot visible with a warning. A heartbeat or idle scan older than 120 seconds also raises a warning. No browser request triggers a scan.

## Sources

[Publisher projection](../../src/dashboard.blood), [controller](../../src/controller.blood), [launcher](../../deploy/service), [views](../../web/src/App.vue), [selection](../../web/src/reviews.ts), [feed](../../web/src/feed.ts), [web server](../../deploy/Caddyfile), [overlay](../../compose.dashboard.yaml).
