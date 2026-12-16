# Private Open Code Review runner

The private Actions workflow requests a scan every five minutes. GitHub may delay scheduled jobs. Each scan reads the open PRs, including drafts, for the six configured repositories in `policy.py`. A PR that closes before a scan is skipped. Rapid pushes can collapse into a single review of the newest head.

Owners, members and collaborators are eligible automatically. Bots are ignored. For another human author, post a standalone PR comment as the owner or a maintainer with write access.

```text
/open-code-review <full 40-character head SHA>
```

A new head needs a new approval. The controller checks again just before publishing one advisory PR comment under the configured owner account. It skips a head with an existing matching report. It reports exclusions explicitly and rejects incomplete results. If publication fails, the runner retains the report for the next scan. After two failed model attempts for a head, dispatch a normal scan manually to retry.

## Boundaries

Keep deployment workflows and runners in a separate private repository.

The controller receives the fine-grained `OCR_GITHUB_TOKEN` Actions secret. Limit it to pull request read/write and metadata for the six repos. Replace it in Actions before expiry. The initial token expires on 15 March 2027 at 23:00 UTC.

The controller sends only the repo and commit IDs to the worker. The worker fetches public Git objects into disposable memory-backed storage and leaves the working tree empty. It never installs dependencies, runs project tests or loads PR workflows. The worker has no GitHub credentials. Neither container mounts the Docker socket. No container ports are published.

The worker uses a private socket to reach the host's loopback Remuda listener. Its key permits only the `ocr` alias, bound to the configured provider profile and model. Claude is a separate CLI login. The host TokenGauge daemon reads Remuda's request log from the default store and synchronizes usage with the fleet.

## Operations

Run the following on the host as the service user.

```sh
cd ~/ocr-runner
docker compose ps
docker compose logs --tail 20 worker
systemctl --user is-active tokengauge.service remuda-serve.service remuda-refresh.timer ocr-proxy.socket
remuda doctor
tokengauge --sync-status
```

Use the **Open Code Review** workflow's **Run workflow** button. Leave smoke unchecked for a normal scan. Checking it reviews a deliberately broken addition function through the paid route and posts nothing. Check the Actions summary and verify that proxy usage increased once in the fleet.

Use a host with compatible binaries and persistent user services.

## Updating

Run `python3 -m unittest` and `actionlint` with the custom runner label configured. A Git push updates the workflow only. Deploy the reviewed Python files, Dockerfile, .dockerignore and compose.yaml to the private host directory `~/ocr-runner`. Keep `bin/ocr` executable. Install changed user units from `systemd/` into `~/.config/systemd/user/` and reload the user manager. When the runner is idle, run `docker compose up -d --build --force-recreate` and verify a scan. Keep the runner volume, which holds the runner registration.

Keep registration and credentials on the deployment host.

To pause scans, disable the workflow in Actions. To stop access to the model immediately, stop the worker and revoke its scoped key in Remuda.
