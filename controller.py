import json
import os
from pathlib import Path
import re
import sys
from urllib.request import Request, urlopen

from policy import REPOS


def api(path, body=None):
    req = Request("https://api.github.com/" + path,
                  data=json.dumps(body).encode() if body is not None else None,
                  headers={"Authorization": "Bearer " + os.environ["OCR_GITHUB_TOKEN"],
                           "Accept": "application/vnd.github+json", "Content-Type": "application/json"})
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
    req = Request("http://worker:8080/review", data=json.dumps(job).encode(),
                  headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=800) as response:
        return json.load(response)


def eligible(root, pr, comments, marker):
    if pr["state"] != "open":
        return False
    if any(c["user"]["login"] == "example-owner" and c["body"].startswith(marker) for c in comments):
        return False
    if pr["user"]["type"] == "User" and pr["author_association"] in {"OWNER", "MEMBER", "COLLABORATOR"}:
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


def format_report(marker, head, result):
    if result.get("skipped"):
        return f'{marker}\n\nOpen Code Review skipped {head[:12]}. No supported files ({result["excluded"]} excluded).'
    comments = result["comments"]
    if result["failed"] or not result["files"]:
        raise ValueError("Incomplete coverage")
    lines = [marker, f"### Open Code Review · `{head[:12]}`",
             f'{result["files"]} reviewed · {result["excluded"]} excluded · {len(comments)} findings']
    for finding in comments:
        title = f'{finding["severity"]} · {finding["path"]}:{finding["start_line"]}'
        body = title + "\n" + finding["content"]
        body = "".join(c if c.isprintable() or c == "\n" else " " for c in body)
        body = re.sub(r"rmd-(?:scoped-)?[a-zA-Z0-9_-]{20,}", "[redacted]", body)
        block = "\n".join("    " + s for s in body.replace("@", "＠").splitlines())
        if sum(map(len, lines)) + len(block) > 40000:
            lines.append("Additional findings omitted due to comment size.")
            break
        lines.append(block)
    return "\n\n".join(lines)


def review_once(job, directory):
    directory.mkdir(mode=0o700, exist_ok=True)
    state = directory / f'{job["repo"]}-{job["number"]}'
    data = json.loads(state.read_bytes()) if state.exists() else {}
    if data.get("head") != job["head"]:
        data = {"head": job["head"], "attempts": 0}
    if "body" in data:
        return data["body"]
    if data["attempts"] >= 2 and os.environ.get("GITHUB_EVENT_NAME") == "schedule":
        print("Two attempts failed. Dispatch the workflow manually to retry.")
        return None

    def save():
        temp = state.with_suffix(".tmp")
        temp.write_text(json.dumps(data))
        temp.replace(state)

    data["attempts"] += 1
    save()
    result = review({k: job[k] for k in ("repo", "base", "head")})
    data["body"] = format_report(job["marker"], job["head"], result)
    save()
    return data["body"]


def process(repo, pr):
    root = f"repos/example-owner/{repo}"
    number, head = pr["number"], pr["head"]["sha"]
    marker = f"<!-- ocr-v1 {repo} {number} {head} -->"
    path = f"{root}/issues/{number}/comments"

    def allowed(current):
        return current["head"]["sha"] == head and eligible(root, current, list(pages(path)), marker)

    if not allowed(pr):
        return
    print(f"Reviewing {repo} #{number} at {head}", flush=True)
    directory = Path.home() / ".ocr-pending"
    job = {"repo": repo, "number": number, "base": pr["base"]["sha"], "head": head, "marker": marker}
    body = review_once(job, directory)
    if body and allowed(api(f"{root}/pulls/{number}")):
        api(path, {"body": body})
        (directory / f"{repo}-{number}").unlink(missing_ok=True)


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "smoke":
        result = review({"smoke": True})
        format_report("smoke", "synthetic", result)
        print("Smoke review complete.", result["files"], "files,", len(result["comments"]), "findings")
        return
    if api("user")["login"] != "example-owner":
        raise RuntimeError("Unexpected publisher")
    failed = False
    for repo in REPOS:
        try:
            for pr in pages(f"repos/example-owner/{repo}/pulls"):
                try:
                    process(repo, pr)
                except Exception as error:
                    print(repo, pr["number"], type(error).__name__, getattr(error, "code", ""))
                    failed = True
        except Exception as error:
            print(repo, type(error).__name__, getattr(error, "code", ""))
            failed = True
    if failed:
        raise SystemExit(1)
    print("Checked all six repositories.")


if __name__ == "__main__":
    main()
