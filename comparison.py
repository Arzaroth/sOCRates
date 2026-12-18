import base64
import hashlib
import io
import json
import re
import struct
import zipfile
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from app_auth import token
from report import html

LIMIT = 850000


class ArtifactRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urlsplit(newurl)
        if url.scheme != "https" or not (url.hostname or "").endswith(
            (
                ".blob.core.windows.net",
                ".actions.githubusercontent.com",
                ".githubusercontent.com",
            )
        ):
            raise ValueError("Unexpected artifact storage")
        return Request(newurl)


def download(root, artifact):
    request = Request(
        f"https://api.github.com/{root}/actions/artifacts/{int(artifact['id'])}/zip"
    )
    request.add_unredirected_header("Authorization", "Bearer " + token())
    with build_opener(ArtifactRedirect).open(request, timeout=30) as response:
        data = response.read(LIMIT + 1)
    return unpack(data, artifact["digest"])


def unpack(data, digest):
    if len(data) > LIMIT or "sha256:" + hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Artifact integrity")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if archive.namelist() != ["comparison.json"]:
                raise ValueError("Unexpected files")
            entry = archive.infolist()[0]
            if entry.file_size > LIMIT or entry.compress_type not in (0, 8):
                raise ValueError("Invalid archive")
            return json.loads(archive.read(entry))
    except (zipfile.BadZipFile, RuntimeError) as error:
        raise ValueError("Bad archive") from error


def image(src):
    raw = base64.b64decode(src, validate=True)
    if not raw.startswith(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR") or len(raw) < 33:
        raise ValueError("Invalid image")
    w, h = struct.unpack(">II", raw[16:24])
    if not (0 < w <= 800 and 0 < h <= 640):
        raise ValueError("Invalid viewport")
    return f'<img alt="Scene" src="data:image/png;base64,{base64.b64encode(raw).decode()}">'


def label(value):
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= 165
        or not value.isprintable()
    ):
        raise ValueError("Invalid label")
    return html(value)


def render(result, base, head, run):
    if (
        result["version"] != 1
        or result["base"] != base
        or result["head"] != head
        or result["samples"] != 11
    ):
        raise ValueError("Stale or unknown comparison")
    before, after = result["metrics"]
    if any(
        not isinstance(row, list)
        or len(row) != 3
        or not all(type(v) in (float, int) and 0 <= v < 1e9 for v in row)
        for row in (before, after)
    ):
        raise ValueError("Invalid measurements")
    parts = [
        f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'">
<title>CI comparison</title><style>
:root{{color-scheme:light dark}}body{{margin:3%;font:15px/1.5 system-ui;max-width:1200px}}
header{{color:light-dark(#11675a,#65d6cc);font-weight:650}}code,small{{opacity:.8}}
.pair{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,370px),1fr));gap:16px}}
img{{width:100%;display:block;border:1px solid #83838360}}figure{{margin:0}}summary{{cursor:pointer}}
table{{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}}
th,td{{text-align:right;padding:10px 5px;border-bottom:1px solid #86868666}}th:first-child{{text-align:left}}
</style><body><header>PR EVIDENCE · ACTIONS RUN {int(run)}</header>
<h1>CI comparison</h1><code>{base[:12]} → {head[:12]}</code>
<p>Advisory measurements supplied by PR code on one hosted Linux runner. No AI review.</p>
<h2>Performance</h2><p>{label(result["workload"])}</p>
<table><tr><th>Metric</th><th>Base</th><th>Head</th><th>Change</th></tr>"""
    ]
    for title, old, new in zip(
        ("Median (ms)", "p95 (ms)", "Peak RSS (MiB)"), before, after
    ):
        change = f"{(new / old - 1) * 100:+.1f}%" if old else "n/a"
        parts.append(
            f"<tr><th>{title}</th><td>{old:,.3f}</td><td>{new:,.3f}</td><td>{change}</td></tr>"
        )
    parts.append(
        "</table><p>One warm-up, then 11 samples per revision in alternating order. p95 is the slowest sample at this size. Small shifts can be noise.</p>"
    )
    if "images" in result:
        a, b, diff = result["images"]
        changed, pixels = result["changed"], result["pixels"]
        if not (
            type(changed) is type(pixels) is int
            and 0 <= changed <= pixels <= 4_000_000
            and pixels
        ):
            raise ValueError("Invalid pixel counts")
        parts.append(f"""<h2>Visual comparison</h2><p>{label(result["scene"])}</p>
<div class="pair"><figure>Base{image(a)}</figure><figure>Head{image(b)}</figure></div>
<details open><summary>{changed:,} of {pixels:,} pixels changed ({100 * changed / pixels:.2f}%)</summary>
{image(diff)}</details>""")
    return "".join(parts) + "</body></html>"


def publish_comparison(api, repo, pr, directory):
    root = f"repos/example-owner/{repo}"
    number, base, head = int(pr["number"]), pr["base"]["sha"], pr["head"]["sha"]

    def eligible(item):
        return (
            item["state"] == "open"
            and item["user"]["type"] == "User"
            and item["author_association"] in {"OWNER", "MEMBER", "COLLABORATOR"}
            and (item["head"]["repo"] or {}).get("full_name") == f"example-owner/{repo}"
            and item["base"]["sha"] == base
            and item["head"]["sha"] == head
        )

    if not eligible(pr) or not all(
        re.fullmatch("[a-f0-9]{40}", s) for s in (base, head)
    ):
        return
    name = f"pr-evidence-{number}-{head}-{base}"
    state = directory / f"{repo}-{number}.comparison"
    if state.exists() and state.read_text() == name:
        return
    entries = api(f"{root}/actions/artifacts?name={name}&per_page=5")["artifacts"]
    for item in entries:
        if item["name"] != name or item["expired"] or item["size_in_bytes"] > LIMIT:
            continue
        run_id = int(item["workflow_run"]["id"])
        run = api(f"{root}/actions/runs/{run_id}")
        if (
            run["event"] != "pull_request"
            or run["path"] != ".github/workflows/evidence.yml"
            or run["conclusion"] != "success"
            or run["head_sha"] != head
            or run["head_repository"]["full_name"] != f"example-owner/{repo}"
        ):
            continue
        report = render(download(root, item), base, head, run_id)
        path = f"{root}/pulls/{number}"
        if not eligible(api(path)):
            return
        info = api(
            path + "/artifacts/ci-comparison",
            {"body": report, "type": "embedded_html", "commit_oid": head},
            method="PUT",
        )
        directory.mkdir(mode=0o700, exist_ok=True)
        state.write_text(name)
        print("Published comparison", repo, number, info["number"])
        return
