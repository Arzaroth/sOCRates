import hashlib
import json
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
        issues[identity] = {
            k: f[k] for k in ("path", "start_line", "content", "severity")
        }
    if result.get("previous"):
        result["absent"] = []
        return {**old, **issues}
    result["absent"] = [old[k] for k in old if k not in issues]
    return issues


def verdict(r):
    if r.get("skipped"):
        return "No supported files"
    if r.get("previous"):
        return (
            "New blockers in follow-up"
            if r["comments"]
            else "No new blockers in follow-up"
        )
    if any(
        f["severity"].lower() in {"critical", "high", "blocker", "major"}
        for f in r["comments"]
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
            lines.append(
                "Behavior analysis unavailable. Findings are independent of this step."
            )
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


REASONS = {
    "too_large": "{reviewable} reviewable files, limit {limit}",
    "budget": "Token budget used up after {done} of {selected} files",
    "incomplete": "Only {done} of {selected} files completed",
    "unavailable": "The model backend did not respond",
    "timeout": "The review ran out of time",
    "range": "The branch was rebased or merged since the last review",
    "failed": "The review worker failed",
}


def failure(body):
    try:
        report = json.loads(body)
        REASONS[report["reason"]].format(**report)
    except (ValueError, LookupError, TypeError):
        return {"reason": "failed"}
    if any(type(v) is not int for k, v in report.items() if k != "reason"):
        return {"reason": "failed"}
    return report


def notice(head, report, retry=False):
    cause = REASONS[report["reason"]].format(**report)
    if report["reason"] == "too_large":
        action = (
            "No review attempt was used. Split the change to get under the limit. "
            "A new commit or base is checked again."
        )
    elif retry:
        action = "The second and final attempt runs on this commit at the next scan."
    else:
        action = (
            "No model review attempts remain for this PR. "
            "New commits only get Git evidence."
        )
    body = f"### Open Code Review · Not reviewed\n\n`{head[:12]}` · {cause}\n\n{action}"
    return f"Not reviewed · {cause}", body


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
        area = (
            "/".join(parts[:2])
            if len(parts) > 2
            else parts[0]
            if len(parts) == 2
            else "Root"
        )
        areas[area].append(f)
    for area, files in sorted(areas.items()):
        yield f"<details><summary>{html(area)} · {len(files)} files</summary>"
        for f in files:
            label = (
                "Reviewed"
                if f["will_review"]
                else f.get("exclude_reason") or "Excluded"
            )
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
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'">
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
body{--removed:light-dark(#a02e25,#ff958e)}.removed{color:var(--removed)}
.network{overflow-x:auto}.network svg{width:100%;min-width:620px}
.pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
.pair img{width:100%;height:auto}.measure{display:grid;grid-template-columns:60px 1fr auto;
gap:6px 12px;align-items:center;margin:15px 0}.measure strong{grid-column:span 2}
.track{background:var(--edge);border-radius:4px;overflow:hidden}.track div{height:10px;background:var(--sub)}
.track:nth-last-child(2) div{background:var(--accent)}
@media(max-width:540px){.pair{grid-template-columns:1fr}}
</style><body>""",
        f"<header><b>OPEN CODE REVIEW</b> · {html(repo)} #{int(number)} · <code>{html(head[:12])}</code>",
        f'<h1 class="{priority}">{verdict(r)}</h1>',
        f"{r.get('files', 0)} files reviewed · {r['excluded']} excluded · {len(comments)} findings</header>",
    ]
    if r.get("evidence_only"):
        return "".join(
            [
                output[0],
                f"<header><b>CHANGE EVIDENCE</b> · {html(repo)} #{int(number)}",
                "<h1>Revision comparison</h1>Git objects and recorded measurements only. No AI review.</header>",
                *comparison_sections(r, head),
                "</body></html>",
            ]
        )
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
    output.extend(comparison_sections(r, head))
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
        output.append(
            "<details><summary>No longer reported · verify before closing</summary>"
        )
        for f in r["absent"]:
            output.append(
                f"<p><code>{html(f['path'])}:{int(f['start_line'])}</code> {html(f['content'][:600])}</p>"
            )
        output.append("</details>")
    output.append("<h2>Code tour</h2>")
    output.extend(tour(r))
    if r.get("edges"):
        output.append(
            '<h2>Import map</h2><p class="meta">Inferred from module names and workflow references.</p>'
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


def graph(edges):
    import textwrap

    rows = edges[:12]
    sources = list(dict.fromkeys(src for src, _, _ in rows))
    targets = list(dict.fromkeys(dst for _, dst, _ in rows))
    height = 68 * max(len(sources), len(targets))

    def y(items, item):
        return round(height * (items.index(item) + 0.5) / len(items))

    yield f'<svg role="img" aria-label="Directed relationships" viewBox="0 0 820 {height}">'
    for src, dst, state in rows:
        a, b = y(sources, src), y(targets, dst)
        color = {
            "added": "var(--accent)",
            "removed": "var(--removed)",
            "same": "var(--sub)",
        }[state]
        dash = 'stroke-dasharray="6 4"' if state == "removed" else ""
        yield (
            f'<path d="M302 {a} C413 {a} 407 {b} 507 {b}" fill="none" stroke="{color}" '
            f'stroke-width="2.5" {dash}><title>{html(src)} → {html(dst)} ({state})</title></path>'
            f'<path d="M506 {b - 5} l11 5 -11 5 z" fill="{color}"/>'
        )
    for x, items in ((0, sources), (518, targets)):
        for name in items:
            center = y(items, name)
            lines = textwrap.wrap(
                name if len(name) <= 68 else "…" + name[-65:],
                34,
                break_on_hyphens=False,
            )
            yield (
                f'<rect x="{x + 1}" y="{center - 27}" width="300" height="54" rx="8" '
                f'fill="var(--paper)" stroke="var(--edge)"><title>{html(name)}</title></rect>'
            )
            for i, line in enumerate(lines[:2]):
                yield (
                    f'<text x="{x + 151}" y="{center + 5 + (i * 17) - (8 if len(lines) > 1 else 0)}" '
                    f'text-anchor="middle" fill="currentColor" font-size="14">{html(line)}</text>'
                )
    yield "</svg>"


def bars(rows):
    for name, old, new in rows:
        scale = max(old, new, 1e-12)
        delta = (
            f"{(new - old) / old:+.1%}"
            if old
            else ("from zero" if new else "unchanged")
        )
        yield f'<div class="measure"><strong>{html(name)}</strong><span>{delta}</span>'
        for label, value in (("Before", old), ("After", new)):
            yield (
                f'<small>{label}</small><div class="track"><div style="width:{100 * value / scale:.3f}%"></div></div>'
                f"<code>{value:,.6g}</code>"
            )
        yield "</div>"


def comparison_sections(r, head):
    data = r.get("comparison") or {}
    if not data:
        return
    yield f'<p class="meta">Comparison · {html(data["from"][:12])} → {html(head[:12])}</p>'
    yield "<h2>Visual comparison</h2>"
    if not data["screens"]:
        yield "<p>No comparable PNG snapshots in this change. The worker did not launch the app.</p>"
    for path, before, after in data["screens"]:
        yield f'<details open><summary>{html(path)}</summary><div class="pair">'
        for label, value in (("Before", before), ("After", after)):
            yield f"<div><h3>{label}</h3>"
            if value and re.fullmatch(r"[a-zA-Z0-9+/]+=*", value):
                yield f'<img alt="{label} · {html(path)}" src="data:image/png;base64,{value}">'
            else:
                yield "<p>Absent at this revision</p>"
            yield "</div>"
        yield "</div></details>"
    if data.get("bytes"):
        yield "<details open><summary>File sizes in bytes · sample of changed paths</summary>"
        yield from bars(data["bytes"])
        yield "</details>"
    yield "<h2>Performance analysis</h2>"
    if data["measurements"]:
        yield "<h3>Repository benchmarks</h3><p>Reported in both revisions. OCR did not rerun them.</p>"
        yield from bars(data["measurements"])
    else:
        yield "<p>No paired application benchmarks were supplied.</p>"
    if data.get("ci"):
        yield (
            "<h3>CI duration in seconds</h3><p>Successful checks with matching names and apps at publication. "
            "Runner conditions vary. Each pair uses its own scale.</p>"
        )
        yield from bars(data["ci"])
    else:
        yield "<p>No comparable completed CI jobs at publication.</p>"
    yield "<h2>Architecture diagram</h2>"
    old = set(map(tuple, data["prior_edges"]))
    new = set(map(tuple, r.get("edges", [])))
    rows = [
        (a, b, state)
        for edges, state in (
            (new - old, "added"),
            (old - new, "removed"),
            (new & old, "same"),
        )
        for a, b in sorted(edges)
    ]
    if rows:
        yield (
            "<p>Inferred imports and workflow references · <b>added</b> · "
            '<strong class="removed">removed (dashed)</strong> · grey unchanged</p>'
        )
    else:
        rows = [(a, b, "same") for a, b, _ in r.get("steps", [])]
        if rows:
            yield "<p>Proposed execution flow from the review, inferred from the diff.</p>"
        else:
            rows = [
                (path, row["page"], "same")
                for row in r.get("contracts") or []
                for path in row["paths"]
            ]
            if rows:
                yield "<p>Changed paths → mapped documentation contracts from either revision.</p>"
    if rows:
        yield '<div class="network">'
        yield from graph(rows)
        yield "</div>"
        if len(rows) > 12:
            yield f"<small>Showing 12 of {len(rows)} relationships.</small>"
    else:
        yield "<p>No relationships could be inferred from this change.</p>"
