import json
import os
import re
import sys
from http.client import HTTPException
from pathlib import Path
from urllib.request import Request, urlopen

from policy import REPOS, baseline_status
from publish import publish, status
from report import classify, verdict

SCAN_ERRORS = (OSError, HTTPException, LookupError, TypeError, ValueError, RuntimeError)


def api(path, body=None, method=None):
    req = Request(
        "https://api.github.com/" + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={
            "Authorization": "Bearer " + os.environ["OCR_GITHUB_TOKEN"],
            "X-GitHub-Api-Version": "2026-03-10",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
        },
    )
    with urlopen(req, timeout=30) as response:
        return json.load(response)


def pages(path):
    page = 1
    while True:
        items = api(f"{path}?per_page=100&page={page}")
        yield from items
        if len(items) < 100:
            return
        page += 1


def review(job):
    req = Request(
        "http://worker:8080/review",
        data=json.dumps(job).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(req, timeout=1200) as response:
        return json.load(response)


def eligible(root, pr, comments, marker):
    if pr["state"] != "open":
        return False
    if any(c["user"]["login"] == "example-owner" and c["body"].startswith(marker) for c in comments):
        return False
    if pr["user"]["type"] == "User" and pr["author_association"] in {
        "OWNER",
        "MEMBER",
        "COLLABORATOR",
    }:
        return True
    command = "/open-code-review " + pr["head"]["sha"]
    for c in comments:
        user = c["user"]["login"]
        if c["body"].strip() != command or not re.fullmatch("[a-zA-Z0-9-]+", user):
            continue
        if user == "example-owner":
            return True
        access = api(f"{root}/collaborators/{user}/permission")
        if access["permission"] in {"admin", "maintain", "write"}:
            return True
    return False


def validate(result):
    if not result.get("skipped") and (result["failed"] or not result["files"]):
        raise ValueError("Incomplete coverage")


def save(state, data):
    temp = state.with_suffix(".tmp")
    temp.write_text(json.dumps(data))
    temp.replace(state)


def review_once(job, directory):
    directory.mkdir(mode=0o700, exist_ok=True)
    state = directory / f"{job['repo']}-{job['number']}"
    data = json.loads(state.read_bytes()) if state.exists() else {}
    if data.get("head") != job["head"] or data.get("base") != job["base"]:
        data = {"head": job["head"], "base": job["base"], "attempts": 0}
    if "result" in data:
        return data["result"]
    if data["attempts"] >= 2 and os.environ.get("GITHUB_EVENT_NAME") == "schedule":
        print("Two attempts failed. Dispatch the workflow manually to retry.")
        return None

    data["attempts"] += 1
    save(state, data)
    result = review({k: job[k] for k in ("repo", "base", "head")})
    validate(result)
    data["result"] = result
    save(state, data)
    return result


def process(repo, pr):
    root = f"repos/example-owner/{repo}"
    number, head, base = pr["number"], pr["head"]["sha"], pr["base"]["sha"]
    marker = f"<!-- ocr-v1 {repo} {number} {head} -->"
    path = f"{root}/issues/{number}/comments"
    if not eligible(root, pr, list(pages(path)), marker):
        return

    def latest():
        current = api(f"{root}/pulls/{number}")
        if current["head"]["sha"] != head or current["base"]["sha"] != base:
            return None
        comments = list(pages(path))
        return comments if eligible(root, current, comments, marker) else None

    print(f"Reviewing {repo} #{number} at {head}", flush=True)
    directory = Path.home() / ".ocr-pending"
    state = directory / f"{repo}-{number}.history"
    previous = json.loads(state.read_bytes()) if state.exists() else {}
    job = {"repo": repo, "number": number, "base": base, "head": head, "marker": marker}
    try:
        result = review_once(job, directory)
        if result is None:
            return
        if latest() is None:
            return
        state_name, description = baseline_status(result.get("baseline", {}))
        status(api, root, head, state_name, description, context="OCR / baseline")
        issues = classify(result, previous)
        history = previous.get("history", [])[-29:] + [
            {"head": head, "count": len(issues), "verdict": verdict(result)}
        ]
        link = publish(api, pages, job, result, history, latest)
        if link:
            save(state, {"history": history, "issues": issues})
            (directory / f"{repo}-{number}").unlink(missing_ok=True)
            status(
                api,
                root,
                head,
                "success",
                f"{verdict(result)} · {result['files']} reviewed · "
                f"{result['excluded']} excluded · {len(issues)} findings",
                link,
            )
    except Exception:
        status(api, root, head, "error", "Review or publication incomplete")
        raise


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "smoke":
        result = review({"smoke": True})
        validate(result)
        if not result.get("analysis") or not result["comments"]:
            raise RuntimeError("Smoke review missed the regression or analysis")
        print(
            "Smoke review complete.", result["files"], "files,", len(result["comments"]), "findings"
        )
        return
    if api("user")["login"] != "example-owner":
        raise RuntimeError("Unexpected publisher")
    failed = False
    for repo in REPOS:
        try:
            for pr in pages(f"repos/example-owner/{repo}/pulls"):
                try:
                    process(repo, pr)
                except SCAN_ERRORS as error:
                    print(repo, pr["number"], type(error).__name__, getattr(error, "code", ""))
                    failed = True
        except SCAN_ERRORS as error:
            print(repo, type(error).__name__, getattr(error, "code", ""))
            failed = True
    if failed:
        raise SystemExit(1)
    print("Checked repositories", ", ".join(REPOS))


if __name__ == "__main__":
    main()
