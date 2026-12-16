REPOS = ("example-service", "example-library", "example-tests", "demo", "example-core", "example-cli", "sample")

BASELINE = {
    ".github/workflows/baseline.yml": "100644 blob ca85ca15db0cfa10a0369fdcb343d9dc131b310f",
    ".repo/brain.py": "100644 blob 9ebbe580c2d25bee484d29ee6fd6d107157f1fc7",
    ".repo/scan": "100755 blob 5af751824a58c62ddb486e78b3358c345d59940a",
    ".repo/security.py": "100644 blob dc2021c7759c421d1f5ac140dd9d8bc79e39d857",
    ".repo/semgrep.yml": "100644 blob 8d31d0b46568f6d511b7dbe2f98025c069e356a7",
}


def baseline_entries(git, head):
    tree = git("ls-tree", head, "--", *BASELINE)
    return {path: entry for entry, path in (row.split("\t", 1) for row in tree.splitlines())}


def baseline_status(entries):
    changed = [path for path, expected in BASELINE.items() if entries.get(path) != expected]
    if changed:
        return "failure", "Review baseline changes: " + ", ".join(changed)
    return "success", "Workflow, validators, scanner and Semgrep rules match the approved baseline"
