import re
from urllib.error import HTTPError

from app_auth import AUTHORS, BOT
from report import artifact, block, clean, summary


def added_lines(patch):
    lines = {}
    line = None
    for row in patch.splitlines():
        if row.startswith("@@"):
            hunk = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)", row)
            line = int(hunk[1]) if hunk else None
        elif line is not None and row.startswith(("+", " ")):
            if row.startswith("+"):
                lines[line] = row[1:]
            line += 1
    return lines


def inline_comments(r, files):
    changes = {f["filename"]: added_lines(f.get("patch") or "") for f in files}
    comments = []
    for finding in r["comments"]:
        path, line = finding["path"], finding["start_line"]
        if (
            finding["state"] != "New"
            or line not in changes.get(path, {})
            or len(comments) >= 20
        ):
            continue
        body = block(f"{finding['severity']} · {finding['content'][:5000]}")
        suggestion = finding.get("suggestion_code")
        if (
            suggestion
            and line == finding.get("end_line")
            and changes[path][line] == finding.get("existing_code")
            and "`" not in suggestion
            and "\n" not in suggestion
            and "\r" not in suggestion
            and clean(suggestion) == suggestion
            and len(suggestion) < 1500
        ):
            body += "\n\n```suggestion\n" + suggestion + "\n```"
        comments.append({"path": path, "line": line, "side": "RIGHT", "body": body})
        finding["inline"] = True
    return comments


def checks(api, root, head, comparison=None):
    results = []
    for suffix in ("check-runs?per_page=100", "status"):
        try:
            response = api(f"{root}/commits/{head}/{suffix}")
        except HTTPError as e:
            if e.code not in (403, 404):
                raise
            e.close()
            continue
        if comparison and "check_runs" in response:
            comparison["ci"] = timing_pairs(
                api, root, comparison["from"], durations(response["check_runs"])
            )
        for c in response.get("check_runs", []):
            results.append(
                {"name": c["name"], "state": c.get("conclusion") or c["status"]}
            )
        for c in response.get("statuses", []):
            if c["context"] != "OCR / review":
                results.append({"name": c["context"], "state": c["state"]})
    return results


def status(api, root, head, state, description, link=None, *, context="OCR / review"):
    data = {"state": state, "context": context, "description": description[:140]}
    if link:
        data["target_url"] = link
    try:
        api(f"{root}/statuses/{head}", data)
    except HTTPError as e:
        if e.code not in (403, 404):
            raise
        e.close()
        print("Commit status not permitted", root, e.code)


def publish(api, pages, job, result, history, latest):
    repo, number, head = job["repo"], job["number"], job["head"]
    root = f"repos/example-owner/{repo}"
    pr = f"{root}/pulls/{number}"
    url = f"https://github.com/example-owner/{repo}/pull/{number}"
    result["checks"] = checks(api, root, head, result.get("comparison"))
    rows = inline_comments(result, pages(pr + "/files")) if result["comments"] else []
    report = artifact(repo, number, head, result, history)
    if latest() is None:
        return False
    link = None
    name = "ocr-evidence" if result.get("evidence_only") else "ocr-review"
    try:
        info = api(
            pr + "/artifacts/" + name,
            {"body": report, "commit_oid": head, "type": "embedded_html"},
            method="PUT",
        )
        link = f"{url}/artifacts/{int(info['number'])}"
    except HTTPError as e:
        if e.code not in (403, 404, 413, 422):
            raise
        e.close()
        print("Artifact unavailable", repo, number, e.code)
    if result.get("evidence_only"):
        return link
    inline = False
    if rows:
        marker = f"<!-- ocr-inline-v1 {head} -->"
        inline = any(
            c["user"]["login"] in AUTHORS
            and (c.get("body") or "").startswith(marker)
            for c in pages(pr + "/reviews")
        )
        if not inline:
            if latest() is None:
                return False
            try:
                api(
                    pr + "/reviews",
                    {
                        "commit_id": head,
                        "event": "COMMENT",
                        "comments": rows,
                        "body": f"{marker}\nOpen Code Review · {len(rows)} new inline findings",
                    },
                )
                inline = True
            except HTTPError as e:
                if e.code not in (403, 422):
                    raise
                e.close()
                print("Inline comments unavailable", repo, number, e.code)
    comments = latest()
    if comments is None:
        return False
    body = summary(job["marker"], head, result, link, inline)
    prefix = f"<!-- ocr-v1 {repo} {number} "
    previous = next(
        (
            c
            for c in reversed(comments)
            if c["user"]["login"] == BOT and c["body"].startswith(prefix)
        ),
        None,
    )
    if previous:
        api(
            f"{root}/issues/comments/{int(previous['id'])}",
            {"body": body},
            method="PATCH",
        )
    else:
        api(f"{root}/issues/{number}/comments", {"body": body})
    return link or url


def post_notice(api, repo, number, comments, body, create=True):
    marker = f"<!-- ocr-notice-v1 {repo} {number} -->"
    body = f"{marker}\n\n{body}"
    root = f"repos/example-owner/{repo}/issues"
    previous = next(
        (
            c
            for c in comments
            if c["user"]["login"] == BOT and c["body"].startswith(marker)
        ),
        None,
    )
    if previous:
        if previous["body"] != body:
            api(f"{root}/comments/{int(previous['id'])}", {"body": body}, "PATCH")
    elif create:
        api(f"{root}/{number}/comments", {"body": body})


def durations(rows):
    from datetime import datetime

    times = {}
    seen = set()
    for c in rows:
        key = (c.get("app", {}).get("id"), c["name"])
        if key in seen:
            times.pop(key, None)
            continue
        seen.add(key)
        if (
            c.get("conclusion") != "success"
            or not c.get("started_at")
            or not c.get("completed_at")
        ):
            continue
        try:
            elapsed = datetime.fromisoformat(
                c["completed_at"]
            ) - datetime.fromisoformat(c["started_at"])
        except (ValueError, TypeError):
            continue
        if elapsed.total_seconds() >= 0:
            times[key] = elapsed.total_seconds()
    return times


def timing_pairs(api, root, base, head_times):
    if not head_times:
        return []
    try:
        rows = api(f"{root}/commits/{base}/check-runs?per_page=100").get(
            "check_runs", []
        )
    except (OSError, ValueError):
        return []
    previous = durations(rows)
    common = previous.keys() & head_times.keys()
    return [
        [key[1], previous[key], head_times[key]]
        for key in sorted(common, key=lambda k: (-head_times[k], k[1]))[:12]
    ]
