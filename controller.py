import json
import re
import sys
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from app_auth import is_publisher, token
from comparison import publish_comparison
from policy import REPOS, baseline_status
from publish import post_notice, publish, status
from report import classify, failure, notice, verdict

SCAN_ERRORS = (OSError, HTTPException, LookupError, TypeError, ValueError, RuntimeError)


def api(path, body=None, method=None):
    req = Request(
        "https://api.github.com/" + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={
            "Authorization": "Bearer " + token(),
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
    try:
        with urlopen(req, timeout=1200) as response:
            return json.load(response)
    except HTTPError as error:
        if error.code == 502:
            try:
                error.report = failure(error.read(4096))
            except (OSError, HTTPException):
                error.report = {"reason": "failed"}
        raise


MENTIONS = ("/socrates", "@example-reviewer", "@socrates", "@sOCRates", "@example-legacy")


def commanded(root, pr, comments):
    commands = {f"{mention} review {pr['head']['sha']}" for mention in MENTIONS}
    for c in comments:
        user = c["user"]["login"]
        if c["body"].strip() not in commands or not re.fullmatch("[a-zA-Z0-9-]+", user):
            continue
        if user == "example-owner":
            return True
        access = api(f"{root}/collaborators/{user}/permission")
        if access["permission"] in {"admin", "maintain", "write"}:
            return True
    return False


def skipped(root, pr, comments):
    lines = {line.rstrip() for line in (pr.get("body") or "").splitlines()}
    return any(f"{mention} skip" in lines for mention in MENTIONS) and not commanded(
        root, pr, comments
    )


def eligible(root, pr, comments, marker):
    if pr["state"] != "open":
        return False
    if any(is_publisher(c["user"]) and c["body"].startswith(marker) for c in comments):
        return False
    if (
        not pr.get("draft")
        and pr["user"]["type"] == "User"
        and pr["author_association"]
        in {
            "OWNER",
            "MEMBER",
            "COLLABORATOR",
        }
    ):
        return True
    return commanded(root, pr, comments)


def validate(result):
    if not result.get("skipped") and (result["failed"] or not result["files"]):
        raise ValueError("Incomplete coverage")


def save(state, data):
    temp = state.with_suffix(".tmp")
    temp.write_text(json.dumps(data))
    temp.replace(state)


MAX_TURNS = 2


def attempts(previous, pending):
    if "attempted" in previous:
        return previous["attempted"]
    heads = [row["head"] for row in previous.get("history", [])]
    if (
        pending
        and not pending.get("result", {}).get("baseline_only")
        and pending["head"] not in heads
    ):
        heads.extend([pending["head"]] * pending.get("attempts", 1))
    return heads


def review_once(job, directory):
    directory.mkdir(mode=0o700, exist_ok=True)
    state = directory / f"{job['repo']}-{job['number']}"
    ledger = state.with_suffix(".history")
    previous = json.loads(ledger.read_bytes()) if ledger.exists() else {}
    pending = json.loads(state.read_bytes()) if state.exists() else {}
    head, base = job["head"], job["base"]
    history = previous.get("history", [])
    turns = attempts(previous, pending)
    if "attempted" not in previous and (pending or job.get("missing_history")):
        previous["attempted"] = turns
        previous["blocked"] = bool(job.get("missing_history"))
        save(ledger, previous)
    if (
        pending.get("head") == head
        and pending.get("base") == base
        and "result" in pending
    ):
        return pending["result"]
    retry = (
        turns == [head]
        and previous.get("worker_502") == head
        and not history
        and not previous.get("blocked")
    )
    if job.get("skip"):
        done = previous.get("skipped") == head
    else:
        done = (
            previous.get("baseline_head") == head
            or previous.get("too_large") == [head, base]
            or (head in turns and not retry)
        )
    if done:
        return None

    unspent = {**previous, "attempted": turns}
    request = {"repo": job["repo"], "base": base, "head": head}
    if (
        len(turns) >= MAX_TURNS
        or (turns and not history and not retry)
        or previous.get("blocked")
        or job.get("skip")
    ):
        request["baseline_only"] = True
        request["evidence_only"] = True
    else:
        if history:
            request["previous"] = history[-1]["head"]
        previous.pop("worker_502", None)
        previous["attempted"] = [*turns, head]
        save(ledger, previous)
        print(f"Reviewing {state.name} turn {len(turns) + 1} at {head}", flush=True)

    try:
        result = review(request)
    except HTTPError as error:
        if error.code == 502 and not turns and not request.get("baseline_only"):
            previous["worker_502"] = head
            save(ledger, previous)
        raise
    if result.get("too_large"):
        save(ledger, unspent)
    elif not result.get("baseline_only"):
        validate(result)
        if "previous" in request:
            result["previous"] = request["previous"]
    if job.get("skip"):
        return {**result, "skip": True}
    save(state, {"head": head, "base": base, "result": result})
    return result


def publish_baseline(root, head, result):
    state, message = baseline_status(result.get("baseline", {}))
    status(api, root, head, state, message, context="OCR / baseline")


def process(repo, pr):
    root = f"repos/example-owner/{repo}"
    number, head, base = pr["number"], pr["head"]["sha"], pr["base"]["sha"]
    marker = f"<!-- ocr-v1 {repo} {number} {head} -->"
    path = f"{root}/issues/{number}/comments"
    comments = list(pages(path))
    if not eligible(root, pr, comments, marker):
        return

    def latest():
        current = api(f"{root}/pulls/{number}")
        if current["head"]["sha"] != head or current["base"]["sha"] != base:
            return None
        comments = list(pages(path))
        return comments if eligible(root, current, comments, marker) else None

    directory = Path.home() / ".ocr-pending"
    state = directory / f"{repo}-{number}.history"
    job = {"repo": repo, "number": number, "base": base, "head": head, "marker": marker}
    job["missing_history"] = not state.exists() and any(
        is_publisher(c["user"])
        and c["body"].startswith(f"<!-- ocr-v1 {repo} {number} ")
        for c in comments
    )

    def decline(report, retry=False):
        current = latest()
        if current is None:
            return
        description, body = notice(head, report, retry)
        status(api, root, head, "error", description)
        post_notice(api, repo, number, current, body)

    def announce(saved):
        decline(saved["notice"]["report"], saved["notice"]["retry"])
        save(state, {k: v for k, v in saved.items() if k != "notice"})

    def recover_baseline(previous):
        if (
            head not in previous.get("attempted", [])
            or previous.get("baseline_head") == head
            or previous.get("skipped") == head
            or any(row["head"] == head for row in previous.get("history", []))
        ):
            return
        baseline = review(
            {"repo": repo, "base": base, "head": head, "baseline_only": True}
        )
        if not baseline.get("baseline_only"):
            raise ValueError("Expected a Git-only baseline")
        if latest() is not None:
            publish_baseline(root, head, baseline)
            previous["baseline_head"] = head
            save(state, previous)

    job["skip"] = skipped(root, pr, comments)
    try:
        result = review_once(job, directory)
    except Exception as error:
        if job["skip"]:
            raise
        try:
            saved = json.loads(state.read_bytes()) if state.exists() else {}
            saved.pop("skipped", None)
            saved["notice"] = {
                "head": head,
                "report": getattr(error, "report", {"reason": "failed"}),
                "retry": saved.get("worker_502") == head,
            }
            save(state, saved)
            announce(saved)
        except SCAN_ERRORS as problem:
            print("Notice unavailable", repo, number, type(problem).__name__)
        raise
    previous = json.loads(state.read_bytes()) if state.exists() else {}
    if result is None:
        if previous.get("skipped") == head and not job["skip"]:
            status(api, root, head, "error", "Not reviewed · No attempts remain")
            del previous["skipped"]
            previous["baseline_head"] = head
            save(state, previous)
        try:
            recover_baseline(previous)
        finally:
            if previous.get("notice", {}).get("head") == head:
                announce(previous)
        return
    try:
        previous.pop("notice", None)
        previous.pop("skipped", None)
        if latest() is None:
            return
        publish_baseline(root, head, result)
        if result.get("too_large"):
            decline(
                {
                    "reason": "too_large",
                    "reviewable": int(result["reviewable"]),
                    "limit": int(result["limit"]),
                }
            )
            previous["too_large"] = [head, base]
            save(state, previous)
            (directory / f"{repo}-{number}").unlink(missing_ok=True)
            return
        if result.get("baseline_only"):
            if result.get("reason") == "range":
                decline({"reason": "range"})
            if result.get("evidence_only"):
                try:
                    publish(api, pages, job, result, [], latest)
                except SCAN_ERRORS as error:
                    print("Evidence unavailable", repo, number, type(error).__name__)
            if result.get("skip"):
                status(api, root, head, "success", "Skipped by the PR description")
                body = f"`{head[:12]}` · Model review skipped by the PR description."
                post_notice(api, repo, number, comments, body, create=False)
                previous["skipped"] = head
                previous.pop("too_large", None)
            else:
                previous["baseline_head"] = head
            save(state, previous)
            (directory / f"{repo}-{number}").unlink(missing_ok=True)
            return
        issues = classify(result, previous)
        history = previous.get("history", [])[-29:] + [
            {"head": head, "count": len(result["comments"]), "verdict": verdict(result)}
        ]
        link = publish(api, pages, job, result, history, latest)
        if link:
            save(state, {**previous, "history": history, "issues": issues})
            (directory / f"{repo}-{number}").unlink(missing_ok=True)
            status(
                api,
                root,
                head,
                "success",
                f"{verdict(result)} · {result['files']} reviewed · "
                f"{result['excluded']} excluded · {len(result['comments'])} findings",
                link,
            )
            try:
                body = f"Superseded by the review of `{head[:12]}`."
                post_notice(api, repo, number, comments, body, create=False)
            except SCAN_ERRORS as error:
                print("Notice unavailable", repo, number, type(error).__name__)
    except Exception:
        status(
            api,
            root,
            head,
            "error",
            "Review or publication incomplete",
        )
        raise


def draft_evidence(repo, number, head):
    if repo not in REPOS or number < 1 or not re.fullmatch("[0-9a-f]{40}", head):
        raise ValueError("Invalid draft")
    root = f"repos/example-owner/{repo}"
    path = f"{root}/pulls/{number}"
    pr = api(path)
    base = pr["base"]["sha"]

    def current(item):
        return (
            item["state"] == "open"
            and item.get("draft")
            and item["user"]["login"] == "example-owner"
            and item["head"]["repo"]["full_name"] == f"example-owner/{repo}"
            and item["head"]["sha"] == head
            and item["base"]["sha"] == base
        )

    if not current(pr):
        raise ValueError("Expected an owner draft at the specified revision")
    request = {
        "repo": repo,
        "base": base,
        "head": head,
        "baseline_only": True,
        "evidence_only": True,
    }
    result = review(request)
    if not result.get("baseline_only") or not current(api(path)):
        raise ValueError("Draft or scope changed")
    publish_baseline(root, head, result)
    if result.get("evidence_only"):
        return publish(
            api,
            pages,
            dict(request, number=number),
            result,
            [],
            lambda: [] if current(api(path)) else None,
        )
    return False


def main():
    if len(sys.argv) == 5 and sys.argv[1] == "draft-evidence":
        print(draft_evidence(sys.argv[2], int(sys.argv[3]), sys.argv[4]))
        return
    if len(sys.argv) > 1 and sys.argv[1] == "smoke":
        result = review({"smoke": True})
        validate(result)
        if not result.get("analysis") or not result["comments"]:
            raise RuntimeError("Smoke review missed the regression or analysis")
        print(
            "Smoke review complete.",
            result["files"],
            "files,",
            len(result["comments"]),
            "findings",
        )
        return
    token()
    failed = False
    for repo in REPOS:
        try:
            for pr in pages(f"repos/example-owner/{repo}/pulls"):
                try:
                    publish_comparison(api, repo, pr, Path.home() / ".ocr-pending")
                except (
                    *SCAN_ERRORS,
                    AttributeError,
                    ArithmeticError,
                    EOFError,
                ) as error:
                    print(
                        "Comparison unavailable",
                        repo,
                        pr["number"],
                        type(error).__name__,
                        getattr(error, "code", ""),
                    )
                try:
                    process(repo, pr)
                except SCAN_ERRORS as error:
                    print(
                        repo,
                        pr["number"],
                        type(error).__name__,
                        getattr(error, "code", ""),
                    )
                    failed = True
        except SCAN_ERRORS as error:
            print(repo, type(error).__name__, getattr(error, "code", ""))
            failed = True
    if failed:
        raise SystemExit(1)
    print("Checked repositories", ", ".join(REPOS))


if __name__ == "__main__":
    main()
