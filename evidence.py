import json
import re
from fnmatch import fnmatchcase
from pathlib import PurePosixPath


def contracts(git, base, head, paths):
    affected = {}
    seen = False
    for rev in (base, head):
        ref = rev + ":brain/impact.json"
        if not git("ls-tree", rev, "--", "brain/impact.json"):
            continue
        if int(git("cat-file", "-s", ref)) > 262144:
            return None
        try:
            mapping = json.loads(git("show", ref))
        except (ValueError, UnicodeError):
            return None
        if not isinstance(mapping, dict) or len(mapping) > 400:
            return None
        seen = True
        for page, patterns in mapping.items():
            if not isinstance(patterns, list) or len(patterns) > 100:
                return None
            for pattern in patterns:
                if not isinstance(pattern, str) or len(pattern) > 500:
                    return None
                hits = {path for path in paths if fnmatchcase(path, pattern)}
                if hits:
                    affected.setdefault(page, set()).update(hits)
    if not seen:
        return None
    return [
        {"page": page, "updated": page in paths, "paths": sorted(hits)}
        for page, hits in sorted(affected.items())
    ]


def imports(git, head, paths):
    names = {}
    for path in paths:
        name = PurePosixPath(path).stem
        names.setdefault(name, []).append(path)
    edges = set()
    scope = set(paths)
    if ".repo/security.py" in paths:
        scope.update({".repo/scan", ".github/workflows/baseline.yml"})
    for path in sorted(scope)[:80]:
        workflow = path.startswith(".github/workflows/") and path.endswith(
            (".yml", ".yaml")
        )
        if (
            not workflow
            and path != ".repo/scan"
            and not re.fullmatch(
                r"[a-zA-Z0-9_./-]+\.(rs|py|js|ts|tsx|go|qml|cpp|h)", path
            )
        ):
            continue
        if not git("ls-tree", head, "--", path):
            continue
        if int(git("cat-file", "-s", head + ":" + path)) > 180000:
            continue
        try:
            source = git("show", head + ":" + path)
        except UnicodeError:
            continue
        for line in source.splitlines():
            if workflow or path == ".repo/scan":
                if line.lstrip().startswith("#"):
                    continue
                for target in re.findall(
                    r"(?:^|\s)(\.repo/[a-zA-Z0-9._/-]+)(?=\s|$)", line
                ):
                    edges.add((path, target))
                if workflow and (
                    action := re.match(
                        r"^\s*(?:-\s+)?uses:\s+([a-zA-Z0-9._/-]+)@", line
                    )
                ):
                    edges.add((path, action[1]))
                if workflow and re.match(r"^\s*cache:\s*true\s*$", line):
                    edges.add((path, "Tool cache"))
                continue
            match = re.match(
                r"^\s*(?:pub\s+)?(?:use|from|import|mod|#include)\s+(.+)", line
            )
            if not match:
                continue
            target = match[1].split(" import ")[0].split(" from ")[-1].split(" as ")[0]
            for token in re.findall(r"\b[A-Za-z_]\w*\b", target.split(";")[0]):
                candidates = names.get(token, [])
                if len(candidates) == 1 and candidates[0] != path:
                    edges.add((path, candidates[0]))
    return sorted(edges)[:40]


def evidence(git, base, head, preview):
    files = preview["files"]
    paths = {f["path"] for f in files}
    return {
        "changes": files,
        "contracts": contracts(git, base, head, paths),
        "edges": imports(git, head, paths),
    }


def png(raw):
    import base64
    import struct

    if not raw.startswith(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR") or len(raw) < 33:
        return None
    width, height = struct.unpack(">II", raw[16:24])
    if not (0 < width <= 8192 and 0 < height <= 8192 and width * height <= 16000000):
        return None
    return base64.b64encode(raw).decode("ascii")


def screenshots(git, read_blob, base, head, paths):
    if read_blob is None:
        return []
    remaining = 480000
    pairs = []
    candidates = sorted(
        p for p in paths if re.fullmatch(r"[\w./ -]{1,240}\.png", p, re.IGNORECASE)
    )
    for path in candidates[:8]:
        versions = []
        for revision in (base, head):
            entry = git("ls-tree", "-l", revision, "--", path)
            if not entry:
                versions.append(None)
                continue
            mode, kind, oid, size = entry.split("\t", 1)[0].split()
            if (
                mode not in ("100644", "100755")
                or kind != "blob"
                or int(size) > remaining
            ):
                break
            image = png(read_blob(oid))
            if not image:
                break
            remaining -= int(size)
            versions.append(image)
        if len(versions) == 2 and versions[0] != versions[1]:
            pairs.append([path, *versions])
    return pairs


def benchmarks(git, rev):
    path = ".github/ocr/benchmarks.json"
    if (
        not git("ls-tree", rev, "--", path)
        or int(git("cat-file", "-s", rev + ":" + path)) > 16384
    ):
        return {}
    try:
        values = json.loads(git("show", rev + ":" + path))
    except (ValueError, RecursionError):
        return {}
    if not isinstance(values, dict):
        return {}
    return {
        label: value
        for label, value in values.items()
        if re.fullmatch(r"[a-zA-Z0-9 ._/-]{1,64} \((ms|s|bytes|MB|ops/s)\)", label)
        and type(value) in (float, int)
        and 0 <= value <= 1e15
    }


def footprint(git, rev, files):
    if not files:
        return {}
    values = {}
    for entry in git("ls-tree", "-l", rev, "--", *files).splitlines():
        meta, _, path = entry.partition("\t")
        size = meta.split()[-1]
        if path in files and size.isdigit():
            values[path] = int(size)
    return values


def comparison(git, base, head, paths, read_blob=None):
    files = sorted(
        path for path in paths if re.fullmatch(r"[a-zA-Z0-9_./-]{1,200}", path)
    )[:12]
    before, after = footprint(git, base, files), footprint(git, head, files)
    old, new = benchmarks(git, base), benchmarks(git, head)
    return {
        "from": base,
        "screens": screenshots(git, read_blob, base, head, paths),
        "measurements": [
            [k, old[k], new[k]] for k in sorted(old.keys() & new.keys())[:16]
        ],
        "prior_edges": imports(git, base, paths),
        "bytes": [
            [path, before.get(path, 0), after.get(path, 0)]
            for path in files
            if before.get(path) != after.get(path)
        ],
    }


def static_comparison(git, read_blob, base, head):
    paths = set(
        git("diff", "--no-renames", "--name-only", "-z", base, head)
        .strip("\x00")
        .split("\x00")[:250]
    )
    paths.discard("")
    return {
        "evidence_only": True,
        "comments": [],
        "excluded": 0,
        "comparison": comparison(git, base, head, paths, read_blob),
        "edges": imports(git, head, paths),
        "contracts": contracts(git, base, head, paths),
    }
