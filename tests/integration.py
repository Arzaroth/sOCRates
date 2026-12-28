import base64
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import xml.etree.ElementTree as ET
import zipfile


def git(*args):
    return subprocess.check_output(["/usr/bin/git", "-C", "repo", *args], text=True).strip()


def put(path, obj):
    Path(path).write_text(json.dumps(obj))


def read(path):
    return json.loads(Path(path).read_text())


def run(case, *args, data=b"", success=True):
    Path("case").write_text(case)
    Path("log").write_text("")
    proc = subprocess.run(["/coverage", "--include-pattern=/src/", "/work/cov", "/socrates", *args],
                          input=data, capture_output=True, timeout=60)
    if (proc.returncode == 0) != success:
        raise AssertionError((case, args, proc.returncode, proc.stderr[-600:], proc.stdout[:300]))
    return proc.stdout


def events(suffix=""):
    return [row for row in map(json.loads, Path("log").read_text().splitlines()) if row[1].endswith(suffix)]


def job(case, obj, status=200):
    body = json.dumps(obj).encode()
    message = f"POST /review HTTP/1.1\r\nContent-Length: {len(body)}\r\n\r\n".encode()+body
    raw = run(case, "worker", data=message)
    assert raw.startswith(f"HTTP/1.1 {status}".encode()), (case, raw[:200])
    return json.loads(raw.split(b"\r\n\r\n")[1])


def scan(case, *, success=True, **changes):
    put("pr", {**pr, **changes})
    run(case, "scan", success=success)
    return [e[2] for e in events("/review")]


def reset(state=None):
    ledger.unlink(missing_ok=True)
    pending.unlink(missing_ok=True)
    if state is not None:
        put(ledger, state)


ledger = Path(".ocr-pending/demo-7.history")
pending = ledger.with_suffix("")
Path("repo").mkdir()
git("init", "--quiet")
git("config", "user.name", "Test")
git("config", "user.email", "test@example.invalid")
Path("repo/.repo").mkdir()
Path("repo/.repo/scan").write_text("echo fixture")
Path("repo/brain").mkdir()
put("repo/brain/impact.json", {"brain/example.md":["*.py","docs/*"]})
Path("repo/.github/ocr").mkdir(parents=True)
Path("repo/.github/workflows").mkdir()
Path("repo/.github/workflows/test.yml").write_text("uses: actions/checkout@1\ncache: true\nrun: .repo/scan\n")
png = b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR"+struct.pack(">II",8,8)+bytes(12)
heads = []
for i in range(3):
    Path("repo/.github/workflows/test.yml").write_text(f"uses: actions/checkout@{i}\ncache: true\nrun: .repo/scan\n")
    Path("repo/maths.py").write_text(f"import lib\n# sum\n    return a {'+-*'[i]} b\n")
    Path("repo/lib.py").write_text(str(i))
    Path("repo/test.png").write_bytes(png+bytes([i]))
    put("repo/.github/ocr/benchmarks.json", {"time (ms)": 100-i})
    git("add", ".")
    git("commit", "-qm", "test")
    heads.append(git("rev-parse","HEAD"))
base, middle, head = heads
pr = dict(state="open",number=7,author_association="OWNER",user=dict(type="User",login="example-owner"),
          head=dict(sha=head,repo=dict(full_name="example-owner/demo")),base=dict(sha=base))
put("pr",pr)
request = dict(repo="demo",head=head,base=base)
run("invalid","worker",data=b"wrong",success=False)
assert job("invalid",dict(request,repo="outside"),502)["reason"] == "failed"
assert job("smoke",{"smoke":True})["files"] == 1
assert job("only",dict(request,baseline_only=True))["baseline_only"] and not events()
static = job("static",dict(request,baseline_only=True,evidence_only=True))
assert static["evidence_only"] and not events() and static["edges"]
assert ["maths.py","lib.py"] in static["edges"]
assert [".github/workflows/test.yml","Tool cache"] in static["edges"]
assert job("range",dict(request,previous="b"*40))["reason"] == "range"
assert job("large",request)["too_large"] and not events()
assert job("empty",request)["skipped"]
assert job("partial",request,502)["reason"] == "budget"
assert len(job("delta",dict(request,previous=middle))["comments"]) == 1 and not events()
result = job("normal",request)
assert result["analysis"] == "Changes addition" and result["steps"]
assert len(result["comments"]) == 1 and "suggestion_code" not in result["comments"][0]
assert result["contracts"][0]["paths"] == ["maths.py"]
assert result["comparison"]["measurements"] == [["time (ms)",100,98]]
assert result["comparison"]["screens"]
result["edges"] = [["maths.py","lib.py"]]
result["comparison"]["prior_edges"] = [["lib.py","other.py"]]
put("result",result)
run("smoke","smoke")
assert scan("normal") == [request]
assert read(ledger)["attempted"] == [head] and not pending.exists()
assert events("/reviews") and events("/comments")
doc = events("/artifacts/ocr-review")[0][2]["body"]
assert "stroke-dasharray" in doc and "Check documentation" in doc
assert "<script>" not in doc and "rmd-scoped-" not in doc and "Changes addition" in doc
assert not scan("normal")
reset()
assert scan("retry",success=False) == [request]
assert read(ledger)["worker_502"] == head
assert scan("failed",success=False) == [request]
assert read(ledger)["attempted"] == [head,head]
assert scan("normal")[0]["baseline_only"]
assert not scan("normal")
reset(dict(attempted=[head,head],skipped=head))
assert not scan("resume")
assert read(ledger)["baseline_head"] == head and "skipped" not in read(ledger)
reset()
scan("notice",success=False)
assert read(ledger)["notice"]["retry"]
assert scan("normal")[0] == request
old = read(ledger)
reset()
scan("large")
assert read(ledger)["attempted"] == [] and not scan("large")
assert scan("skip",body="/socrates skip")[0]["baseline_only"]
assert not scan("skip",body="/socrates skip")
assert scan("override",body="/socrates skip") == [request]
reset()
assert scan("old")[0]["baseline_only"] and read(ledger)["blocked"]
reset()
assert not scan("draft",draft=True)
assert scan("manual",draft=True) == [request]
reset()
scan("stale",success=False)
assert pending.exists() and not events("/comments")
assert not scan("normal") and not pending.exists()
reset()
scan("uncached",success=False)
assert pending.exists() and not scan("normal")
reset()
scan("fallback")
assert "Wrong sign" in events("/comments")[0][2]["body"]
reset()
scan("forbidden")
reset()
scan("empty")
reset()
scan("silent")
assert "No findings reported" in events("/comments")[0][2]["body"]
reset()
scan("range")
assert events("/comments") and read(ledger)["baseline_head"] == head
old["attempted"] = [middle]
old["history"][0]["head"] = middle
reset(old)
assert scan("patch")[0]["previous"] == middle
assert events("/comments/126") and not events("/reviews")
reset()
put(pending,dict(head=head,base=base,attempts=2,result=result))
assert not scan("normal") and read(ledger)["attempted"] == [head,head]
run("bad","draft-evidence","demo","7",head,success=False)
put("pr",dict(pr,draft=True))
run("draft","draft-evidence","demo","7",head)
assert events("/artifacts/ocr-evidence")
with zipfile.ZipFile("archive.zip","w",zipfile.ZIP_DEFLATED) as z:
    z.writestr("comparison.json",json.dumps(dict(base=base,head=head,version=1,samples=11,
        metrics=[[1,2,3],[2,3,4]],workload="startup",scene="scene",changed=1,pixels=64,
        images=[base64.b64encode(png).decode()]*3)))
scan("compare")
assert events("/artifacts/ci-comparison")
store = Path(".local/share/remuda/credentials")
for login in ["codex/primary","claude/secondary"]:
    (store/login).parent.mkdir(parents=True,exist_ok=True)
    put(store/(login+".json"),{})
    put(store/(login+".meta.json"),dict(accountId=login,credsDigest=hashlib.sha256(b"{}").hexdigest()))
run("setup","configure","--from-stdin",data=b"a"*64,success=False)
run("setup","configure")
rules = store/".routing/rules.json"
initial = read(rules)["routing"]
run("setup","configure",success=False)
run("setup","fallback","on")
assert read(rules)["routing"]["aliases"][0]["models"][-1].startswith("claude/")
run("setup","fallback","off")
assert read(rules)["routing"] == initial
put(rules,dict(routing=initial,version="stale"))
run("setup","fallback","on",success=False)
tree = ET.parse("cov/socrates/cobertura.xml")
total = hit = 0
for file in tree.iter("class"):
    lines = list(file.iter("line"))
    missed = [line.get("number") for line in lines if line.get("hits") == "0"]
    total += len(lines)
    hit += len(lines) - len(missed)
    if missed:
        print(file.get("filename"),"uncovered",*missed)
print(f"{hit}/{total} lines covered ({hit/total:.2%})")
if hit * 100 < total * 98:
    raise SystemExit(1)
