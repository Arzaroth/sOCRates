import json
import os
import re
import shutil
import subprocess
import tempfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from evidence import evidence
from overview import summarize
from policy import REPOS, baseline_entries

TOKEN_BUDGET = 360000


def completed_review(run):
    result = json.loads(run.stdout)
    manifest = result.get("manifest") or {}
    coverage = manifest.get("coverage") or {}
    tokens = (result.get("summary") or {}).get("total_tokens", 0)
    if type(tokens) is not int:
        tokens = 0
    selected = len(coverage.get("selected") or [])
    done = len(coverage.get("completed") or []) + len(coverage.get("reused") or [])
    failed = len(coverage.get("failed") or [])
    if (
        run.returncode
        or result.get("status") != "complete"
        or manifest.get("terminal_state") != "complete"
        or not selected
        or done != selected
        or failed
    ):
        reason = "budget" if tokens >= TOKEN_BUDGET else "incomplete"
        print(
            f"OCR {reason} exit={run.returncode} tokens={tokens} "
            f"selected={selected} done={done} failed={failed}",
            flush=True,
        )
        raise RuntimeError("Review did not complete")
    return result, coverage


def review(job, home):
    repo = home / "repo"
    repo.mkdir()
    config = home / ".opencodereview"
    config.mkdir()
    shutil.copyfile("/run/ocr/config.json", config / "config.json")
    env = {
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "HOME": str(home),
        "LC_ALL": "C.UTF-8",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_ALLOW_PROTOCOL": "https",
    }

    def git(*args):
        return subprocess.run(
            ["git", *args],
            cwd=repo,
            env=env,
            capture_output=True,
            check=True,
            timeout=100,
            text=True,
        ).stdout.strip()

    git("init", "--quiet", "--template=")
    if job == {"smoke": True}:
        for i, expr in enumerate(("a + b", "a - b")):
            (repo / "maths.py").write_text(
                f'def add(a, b):\n    """Return the sum."""\n    return {expr}\n'
            )
            git("add", "maths.py")
            git(
                "-c",
                "user.name=OCR",
                "-c",
                "user.email=ocr@example.invalid",
                "commit",
                "-qm",
                "test fixture",
            )
            if not i:
                base = git("rev-parse", "HEAD")
        head = git("rev-parse", "HEAD")
        (repo / "maths.py").unlink()
    else:
        name, base, head = job["repo"], job["base"], job["head"]
        if name not in REPOS or not all(re.fullmatch("[0-9a-f]{40}", s) for s in (base, head)):
            raise ValueError("Invalid input")
        git(
            "fetch",
            "--no-tags",
            "--no-recurse-submodules",
            "--filter=blob:none",
            f"https://github.com/example-owner/{name}.git",
            base,
            head,
        )
        git("remote", "add", "origin", f"https://github.com/example-owner/{name}.git")
        git("config", "remote.origin.promisor", "true")
        git("config", "remote.origin.partialclonefilter", "blob:none")
        git("update-ref", "HEAD", head)
        base = git("merge-base", base, head)

    command = [
        "ocr",
        "review",
        "--from",
        base,
        "--to",
        head,
        "--format",
        "json",
        "--audience",
        "agent",
    ]
    preview = json.loads(
        subprocess.run(
            command + ["--preview"], cwd=repo, env=env, timeout=120, capture_output=True, check=True
        ).stdout
    )
    facts = evidence(git, base, head, preview)
    facts["baseline"] = baseline_entries(git, head)
    if not preview["reviewable_count"]:
        return {
            **facts,
            "skipped": True,
            "comments": [],
            "files": 0,
            "failed": 0,
            "excluded": preview["excluded_count"],
        }
    run = subprocess.run(
        command
        + [
            "--effort",
            "low",
            "--concurrency",
            "1",
            "--timeout",
            "8",
            "--max-tokens-budget",
            str(TOKEN_BUDGET),
        ],
        cwd=repo,
        env=env,
        timeout=540,
        check=False,
        capture_output=True,
    )
    result, coverage = completed_review(run)
    comments = result.get("comments") or []
    overview = summarize(git, base, head, facts["changes"], comments)
    return {
        **facts,
        **overview,
        "comments": comments,
        "files": result["summary"]["files_reviewed"],
        "excluded": len(coverage.get("excluded") or []),
        "failed": len(coverage.get("failed") or []),
    }


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        try:
            size = int(self.headers["Content-Length"])
            if self.path != "/review" or not 1 <= size <= 512:
                raise ValueError("Invalid request")
            job = json.loads(self.rfile.read(size))
            with tempfile.TemporaryDirectory() as home:
                response = json.dumps(review(job, Path(home))).encode()
        except (
            OSError,
            LookupError,
            TypeError,
            ValueError,
            RuntimeError,
            subprocess.SubprocessError,
        ) as error:
            print("Review failed", type(error).__name__, flush=True)
            self.send_error(502, "Review failed")
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(response)))
        self.end_headers()
        self.wfile.write(response)


if __name__ == "__main__":
    os.umask(0o077)
    proxy = subprocess.Popen(
        [
            "socat",
            "TCP-LISTEN:8317,bind=127.0.0.1,reuseaddr,fork",
            "UNIX-CONNECT:/run/ocr/remuda.sock",
        ]
    )
    server = HTTPServer(("0.0.0.0", 8080), Handler)
    server.timeout = 5
    while proxy.poll() is None:
        server.handle_request()
    raise SystemExit(1)
