REPOS = ("example-service", "example-library", "example-tests", "demo", "example-core", "example-cli", "sample")

BASELINE = {
    ".claude/skills/brain/SKILL.md": "100644 blob a6b6df94b25f675a38e9a22b74a8c5bf06f03a47",
    ".github/workflows/baseline.yml": "100644 blob c3d80e72b98b0912398b10ec97921ac3d49a0492",
    ".github/workflows/evidence.yml": "100644 blob 7320a9d3ad60aa721135b0996c221f3f3c6ef7c9",
    ".repo/baseline.json": "100644 blob da47257d501d33e197b35583d7b410569c31bc77",
    ".repo/brain.py": "100644 blob 0b0bdcf9394c261ab3de645c5be9181002de9550",
    ".repo/decisions.py": "100644 blob 1176d1ae905e85598a8fac878249dd4d379815c6",
    ".repo/evidence.py": "100644 blob ba1153fd3733b63a57dbe72146cea9e88d63e3fa",
    ".repo/scan": "100755 blob 5af751824a58c62ddb486e78b3358c345d59940a",
    ".repo/security.py": "100644 blob 7f9a3af464035be9f7956f885bbb6a435015b365",
    ".repo/semgrep.yml": "100644 blob 8d31d0b46568f6d511b7dbe2f98025c069e356a7",
    ".repo/stack.py": "100644 blob 268835da553cde0be7916d2528df75d0d8802c94",
    "CLAUDE.md": "100644 blob 43c994c2d3617f947bcb5adf1933e21dabe46bb5",
    "mise-tasks/audit": "100755 blob b17974e366a68e374109508f874fc1af28399bf8",
    "mise-tasks/check": "100755 blob bc0fd8205db9f75763a7a0581db1737a31ccb7c3",
    "mise-tasks/gate": "100755 blob 5b9131dffe29d4d90dda7bb1bf07a8f5efbb9a61",
    "mise-tasks/why": "100755 blob dda3cf70da09114bd7944f5a680d54c505da1626",
}


def baseline_entries(git, head):
    tree = git("ls-tree", head, "--", *BASELINE)
    return {path: entry for entry, path in (row.split("\t", 1) for row in tree.splitlines())}


def baseline_status(entries):
    changed = [path for path, expected in BASELINE.items() if entries.get(path) != expected]
    if changed:
        return "failure", "Review baseline changes: " + ", ".join(changed)
    return "success", "Managed files and manifest match the approved baseline"
