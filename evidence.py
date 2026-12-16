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
    for path in sorted(paths)[:80]:
        if not re.fullmatch(r"[a-zA-Z0-9_./-]+\.(rs|py|js|ts|tsx|go|qml|cpp|h)", path):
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
            match = re.match(r"^\s*(?:pub\s+)?(?:use|from|import|mod|#include)\s+(.+)", line)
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
