REPOS = ("example-service", "example-library", "example-tests", "demo", "example-core", "example-cli", "sample")

BASELINE = {
    ".github/workflows/baseline.yml": "100644 blob 0ad2049b60fa61a7a47247962b3ad06aa8807ebd",
    ".repo/brain.py": "100644 blob ae9946389d72bbfdd9d71ca4c937bf2176cf769f",
    ".repo/scan": "100755 blob 5af751824a58c62ddb486e78b3358c345d59940a",
    ".repo/security.py": "100644 blob b8e5f80a43bdb3fccd6960438ca48e7db86bb597",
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
