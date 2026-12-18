import hashlib
import re
from collections import defaultdict
from html import escape


def clean(text):
    text = "".join(c for c in str(text) if c.isprintable() or c == "\n")
    return re.sub(r"rmd-(?:scoped-)?[a-zA-Z0-9_-]{20,}", "[redacted]", text)


def html(text):
    return escape(clean(text))


def block(text):
    return "\n".join("    " + s for s in clean(text).replace("@", "＠").splitlines())


def key(f):
    code = (f.get("existing_code") or "").strip()
    identity = (f["path"], f.get("category"), code or f["content"])
    return hashlib.sha256(repr(identity).encode()).hexdigest()[:24]


def classify(result, previous):
    current = result.get("comments", [])
    old = previous.get("issues", {})
    issues = {}
    if result.get("previous"):
        current = result["comments"] = [f for f in current if key(f) not in old]
    for f in current:
        identity = key(f)
        while identity in issues:
            identity += "+"
        f["id"] = identity
        f["state"] = "Recurring" if identity in old else "New"
        issues[identity] = {k: f[k] for k in ("path", "start_line", "content", "severity")}
    if result.get("previous"):
        result["absent"] = []
        return {**old, **issues}
    result["absent"] = [old[k] for k in old if k not in issues]
    return issues


def verdict(r):
    if r.get("skipped"):
        return "No supported files"
    if r.get("previous"):
        return "New blockers in follow-up" if r["comments"] else "No new blockers in follow-up"
    if any(
        f["severity"].lower() in {"critical", "high", "blocker", "major"} for f in r["comments"]
    ):
        return "High-priority findings"
    return "Findings to review" if r["comments"] else "No findings reported"


def scope(r, head):
    if r.get("previous"):
        return f"Final review (2/2) · {r['previous'][:12]}..{head[:12]} only. Earlier findings were not rechecked."
    return "Initial review · One follow-up available on new commits."


def summary(marker, head, r, link=None, inline=True):
    lines = [
        marker,
        scope(r, head),
        f"### Open Code Review · {verdict(r)}",
        f"`{head[:12]}` · {r.get('files', 0)} reviewed · {r['excluded']} excluded",
    ]
    if r.get("skipped"):
        lines.append("Review skipped. No supported files.")
    else:
        findings = r["comments"]
        new = sum(f.get("state") == "New" for f in findings)
        lines.append(
            f"{new} new · {len(findings) - new} recurring · {len(r.get('absent', []))} no longer reported"
        )
        if r.get("impact"):
            lines.append(
                f"**{r['impact'].capitalize()} impact** · {r['confidence']} confidence in assessment"
            )
        if r.get("analysis"):
            lines.append(block(r["analysis"].split("\n\n")[0][:550]))
        elif not r.get("previous"):
            lines.append("Behavior analysis unavailable. Findings are independent of this step.")
    if link:
        lines.append(f"[Open the review artifact]({link})")
    else:
        lines.append("Artifact unavailable. See findings below.")
    details = []
    for f in r.get("comments", []):
        if link and inline and f.get("inline"):
            continue
        row = block(f"{f['severity']} · {f['path']}:{f['start_line']}\n{f['content']}")
        if sum(map(len, details)) + len(row) > 40000:
            details.append("Additional findings omitted due to size.")
            break
        details.append(row)
    if details:
        lines += [
            "<details><summary>Findings outside inline comments</summary>",
            *details,
            "</details>",
        ]
    return "\n\n".join(lines)


def prose(markdown):
    rows = []
    for line in markdown.splitlines():
        if not line.strip():
            continue
        if line.startswith("|"):
            cells = line.strip("|").split("|")
            if all(re.fullmatch(r"[ :\-]+", c) for c in cells):
                continue
            row = "".join(f"<td>{html(c.strip())}</td>" for c in cells)
            if rows and rows[-1].endswith("</table>"):
                rows[-1] = rows[-1][:-8] + f"<tr>{row}</tr></table>"
            else:
                rows.append(f"<table><tr>{row}</tr></table>")
        elif line.startswith("#"):
            rows.append(f"<h3>{html(line.lstrip('# '))}</h3>")
        else:
            rows.append(f"<p>{html(line)}</p>")
    rendered = re.sub(r"`([^`<>\n]+)`", r"<code>\1</code>", "".join(rows))
    return re.sub(r"\*\*([^*<>\n]+)\*\*", r"<b>\1</b>", rendered)


def tour(r):
    areas = defaultdict(list)
    for f in r.get("changes", []):
        parts = f["path"].split("/")
        area = "/".join(parts[:2]) if len(parts) > 2 else parts[0] if len(parts) == 2 else "Root"
        areas[area].append(f)
    for area, files in sorted(areas.items()):
        yield f"<details><summary>{html(area)} · {len(files)} files</summary>"
        for f in files:
            label = "Reviewed" if f["will_review"] else f.get("exclude_reason") or "Excluded"
            yield (
                f"<p><code>{html(f['path'])}</code> · {html(f['status'])} "
                f'<b class="good">+{int(f.get("insertions", 0))}</b> / −{int(f.get("deletions", 0))} · {html(label)}</p>'
            )
            if f["path"] in r.get("areas", {}):
                yield f"<p>{html(r['areas'][f['path']])}</p>"
        yield "</details>"


def artifact(repo, number, head, r, history):
    comments = r.get("comments", [])
    skipped = r.get("skipped")
    analysis = r.get("analysis") or "Behavior analysis unavailable."
    priority = "warn" if comments or skipped else "good"
    output = [
        """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Open Code Review</title>
<style>
:root{color-scheme:light dark;--ink:light-dark(#192e3e,#e4edf3);--sub:light-dark(#536479,#b1c2d4);
--edge:light-dark(#d5dfe6,#364759);--paper:light-dark(#fff,#101922);--accent:light-dark(#00696c,#65d6cc)}
*{box-sizing:border-box}body{max-width:980px;margin:auto;padding:clamp(16px,4vw,48px);background:var(--paper);
font:15px/1.55 system-ui;color:var(--ink);overflow-wrap:anywhere}h1{font-size:clamp(24px,4vw,36px);line-height:1.15;
letter-spacing:-.03em;margin:12px 0}h2{font-size:20px;margin-top:32px}h3{font-size:16px}
small,.meta{color:var(--sub);font-size:13px}header{border-top:4px solid var(--accent);padding:16px 0}
b,.good,summary{color:var(--accent)}.warn{color:light-dark(#994417,#ffae79)}
section,details,article{border:1px solid var(--edge);border-radius:10px;padding:14px 18px;margin:9px 0}
summary{cursor:pointer;font-weight:600}summary:hover{text-decoration:underline}
section p:first-child{margin-top:0}section p:last-child{margin-bottom:0}
code,pre{font:13px/1.6 ui-monospace,monospace;white-space:pre-wrap;overflow-wrap:anywhere}
code{padding:2px 4px;background:light-dark(#eef3f6,#223040);border-radius:4px}
table{width:100%;border-collapse:collapse;font-size:14px}td{padding:7px;border-bottom:1px solid var(--edge)}
tr:first-child{font-weight:bold}.edge{display:grid;grid-template-columns:1fr 30px 1fr;align-items:center;text-align:center;gap:6px;margin:8px 0}
</style><body>""",
        f"<header><b>OPEN CODE REVIEW</b> · {html(repo)} #{int(number)} · <code>{html(head[:12])}</code>",
        f'<h1 class="{priority}">{verdict(r)}</h1>',
        f"{r.get('files', 0)} files reviewed · {r['excluded']} excluded · {len(comments)} findings</header>",
    ]
    output.append(f"<p>{html(scope(r, head))}</p>")
    if not skipped and not r.get("previous"):
        output.append(f"<section>{prose(analysis[:24000])}</section>")
    if r.get("impact"):
        output.append(
            f"<p><b>{html(r['impact'].capitalize())} impact</b> · {html(r['reason'])}</p>"
        )
        output.append(
            f"<p><b>{html(r['confidence'].capitalize())} confidence in assessment</b> · {html(r['limits'])}</p>"
        )
    if r.get("steps"):
        output.append(
            '<h2>How the change works</h2><p class="meta">Inferred from the diff. Expand a step for details.</p>'
        )
        for i, (src, dst, action) in enumerate(r["steps"], 1):
            output.append(
                f"<details><summary>{i}. {html(src)} → {html(dst)}</summary><p>{html(action)}</p></details>"
            )
    output.append("<h2>Findings</h2>")
    for f in comments:
        output.append(
            f"<article><b>{html(f['severity']).upper()} · {html(f['state'])}</b> "
            f"<code>{html(f['path'])}:{int(f['start_line'])}</code>{prose(f['content'][:5000])}"
        )
        if f.get("suggestion_code"):
            output.append(
                f"<details><summary>Suggested change</summary><pre>{html(f['suggestion_code'][:2500])}</pre></details>"
            )
        output.append("</article>")
    if not comments:
        output.append(
            "<p>No supported changes to review.</p>"
            if skipped
            else "<p>No findings in the reviewed scope.</p>"
        )
    if r.get("absent"):
        output.append("<details><summary>No longer reported · verify before closing</summary>")
        for f in r["absent"]:
            output.append(
                f"<p><code>{html(f['path'])}:{int(f['start_line'])}</code> {html(f['content'][:600])}</p>"
            )
        output.append("</details>")
    output.append("<h2>Code tour</h2>")
    output.extend(tour(r))
    if r.get("edges"):
        output.append(
            '<h2>Import map</h2><p class="meta">Likely references between changed files, inferred from module names.</p>'
        )
        groups = defaultdict(list)
        for src, dst in r["edges"]:
            groups[src].append(dst)
        for src, targets in groups.items():
            output.append(f"<details open><summary>{html(src)}</summary>")
            for dst in targets:
                output.append(
                    f'<div class="edge"><code>{html(src)}</code><b>→</b><code>{html(dst)}</code></div>'
                )
            output.append("</details>")
    output.append(
        "<h2>Verification</h2><p>Static review only. OCR did not execute PR code or tests.</p>"
    )
    if r.get("analysis"):
        output.append(
            f"<p>Overview based on excerpts from {int(r.get('sampled', 0))} reviewed files and OCR findings.</p>"
        )
    for check in r.get("checks", []):
        output.append(f"<p>{html(check['name'])} · <b>{html(check['state'])}</b></p>")
    if not r.get("checks"):
        output.append("<p>CI results unavailable at review time.</p>")
    output.append("<h3>Brain contracts</h3>")
    if r.get("contracts") is None:
        output.append("<p>No readable contract map.</p>")
    elif not r["contracts"]:
        output.append("<p>No matched contracts.</p>")
    for page in r.get("contracts") or []:
        label = "Page changed" if page["updated"] else "Check for drift"
        output.append(
            f"<details><summary>{label} · {html(page['page'])}</summary><pre>{html(chr(10).join(page['paths']))}</pre></details>"
        )
    output.append("<h2>Review history</h2>")
    for row in reversed(history):
        output.append(
            f"<p><code>{html(row['head'][:12])}</code> · {html(row['verdict'])} · {int(row['count'])} findings</p>"
        )
    return "".join(output) + "</body></html>"
