#!/usr/bin/python3
import hashlib
import json
import os
import shutil
import sys
import zipfile
from pathlib import Path

args = sys.argv[1:]
tool = Path(sys.argv[0]).name
case = Path("/work/case").read_text().strip()


def reply(data):
    print(json.dumps(data))
    raise SystemExit


if tool == "git":
    if args[0] == "fetch":
        args = ["fetch", "--quiet", "/work/repo", *args[-2:]]
        os.environ["GIT_ALLOW_PROTOCOL"] = "file"
    os.execv("/usr/bin/git", ["git", *args])

if tool == "ocr":
    file = dict(path="maths.py", will_review=True, insertions=1, deletions=1)
    if "--preview" in args:
        count = {"large": 31, "empty": 0}.get(case, 1)
        reply(dict(files=[file] if count else [], reviewable_count=count, excluded_count=0))
    budget = int(args[args.index("--max-tokens-budget") + 1])
    assert budget == (270000 if case == "delta" else 540000)
    coverage = dict(selected=["maths.py"], completed=["maths.py"], reused=[], excluded=[], failed=[])
    if case == "partial":
        coverage["completed"] = []
    finding = dict(path="maths.py", severity="HIGH", category="correctness",
                   content="Wrong sign @someone <script> rmd-scoped-0123456789abcdefghijk",
                   start_line=3, existing_code="    return a - b", suggestion_code="anything")
    reply(dict(status="complete", summary=dict(files_reviewed=1, total_tokens=budget),
               manifest=dict(terminal_state="complete", coverage=coverage),
               comments=[dict(finding, severity="low"), dict(finding, start_line=1), finding, finding]))

assert tool == "curl"
if "-K" in args:
    assert "-H" not in args
    shutil.copyfile("/work/archive.zip", args[args.index("-o")+1])
    raise SystemExit
url = args[-1]
method = args[args.index("-X")+1] if "-X" in args else "GET"
body = json.loads(Path(args[args.index("--data-binary")+1][1:]).read_text()) if "--data-binary" in args else {}
with open("/work/log", "a") as out:
    print(json.dumps([method,url,body]), file=out)
if url.endswith("/zip"):
    print("https://x.actions.githubusercontent.com/download", end="")
    raise SystemExit
if url.startswith("https://api.github.com/"):
    header = Path(args[args.index("-H")+1][1:]).read_text()
    assert "Authorization: Bearer " in header
pr = json.loads(Path("/work/pr").read_text())
head, base = pr["head"]["sha"], pr["base"]["sha"]
data = {}
status = 200
bot = dict(id=10003,login="example-reviewer[bot]")
if url.endswith("/access_tokens"):
    assert body["permissions"] == dict(actions="read",pull_requests="write",statuses="write")
    data = dict(token="fixture")
elif url.startswith("http://127.0.0.1:"):
    result = dict(summary="Changes addition", impact="low", reason="One line", confidence="high",
                  limits="Check math",areas=[dict(path="maths.py",change="Subtracts")],
                  steps=[dict(source="Input",target="Sum",action="Subtract")])
    data = dict(choices=[dict(message=dict(content=json.dumps(result)))])
elif url.startswith("http://worker:"):
    if case in ("retry","failed","notice"):
        status, data = 502, dict(reason="budget",done=1,selected=2)
    elif case == "large":
        data = dict(too_large=True,reviewable=31,limit=30,baseline={})
    elif body.get("baseline_only") or case == "range":
        data = dict(baseline_only=True,baseline={},evidence_only=bool(body.get("evidence_only")),comments=[])
        if case == "range":
            data["reason"] = "range"
    else:
        data = json.loads(Path("/work/result").read_text())
        if case == "silent":
            data.update(analysis="",comments=[])
        if case == "empty":
            data.update(skipped=True,comments=[])
elif "/pulls?" in url:
    data = [pr] if "/demo/" in url else []
elif "/actions/artifacts?" in url:
    if case == "compare":
        name = f"pr-evidence-7-{head}-{base}"
        digest = hashlib.sha256(Path("/work/archive.zip").read_bytes()).hexdigest()
        data = dict(artifacts=[dict(name=name,expired=False,size_in_bytes=450,id=17,
                                   workflow_run=dict(id=14),digest="sha256:"+digest)])
elif "/actions/runs/" in url:
    data = dict(event="pull_request",path=".github/workflows/evidence.yml",conclusion="success",
                head_sha=head,head_repository=dict(full_name="example-owner/demo"))
elif url.endswith("/pulls/7"):
    data = pr
    if case == "stale":
        data["head"]["sha"] = "e"*40
elif "/comments?" in url:
    data = [dict(id=123,user=dict(login="writer"),body=f"/socrates review {head}")] if case in ("manual","override") else []
    if case in ("old","retry","notice","failed","patch","override"):
        data += [dict(id=125,user=bot,body="<!-- ocr-notice-v1 demo 7 -->")]
    if case in ("old","patch"):
        data += [dict(id=126,user=bot,body="<!-- ocr-v1 demo 7 old -->")]
elif "/collaborators/" in url:
    data = dict(permission="write")
elif "/check-runs?" in url:
    data = dict(check_runs=[dict(name="test",app=dict(id=3),conclusion="success",
                                 started_at="2026-01-01T10:00:00Z",completed_at="2026-01-01T10:01:00Z")])
elif url.endswith("/status"):
    data = dict(statuses=[dict(context="build",state="success")])
elif "/files?" in url:
    data = [dict(filename="maths.py",patch="@@ -2,2 +2,2 @@\n ctx\n-a\n+b")]
elif "/reviews?" in url:
    data = []
elif "/artifacts/" in url:
    status = {"fallback":422,"uncached":500}.get(case,200)
    data = dict(number=23)
elif url.endswith("/reviews") and case == "fallback":
    status = 422
elif "/issues/comments/" in url and case == "notice":
    status = 503
elif "/statuses/" in url and case == "forbidden":
    status = 403
print(json.dumps(data))
print(status,end="")
