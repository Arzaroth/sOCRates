import fcntl
import json
import os
import sys
import tempfile
from pathlib import Path

from configure import digest

LOGIN = "claude/secondary"
TARGET = "claude/example-secondary"
STORE = Path.home() / ".local/share/remuda/credentials"


def encode(routing):
    return json.dumps(routing, separators=(",", ":"), ensure_ascii=False)


def named(entries, name):
    return next(e for e in entries if e["name"] == name)


def grant(store):
    meta = json.loads((store / f"{LOGIN}.meta.json").read_bytes())
    if meta["credsDigest"] != digest((store / f"{LOGIN}.json").read_bytes()):
        raise RuntimeError("Account metadata is stale")
    return "claude/" + digest(meta["accountId"].encode())


def switch(enabled, store=STORE):
    path = store / ".routing/rules.json"
    with (store / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        document = json.loads(path.read_bytes())
        routing = document["routing"]
        if document["version"] != digest(encode(routing).encode()):
            raise RuntimeError("Routing checksum mismatch")
        before = encode(routing)
        group = named(routing["groups"], "ci")
        alias = named(routing["aliases"], "ocr")
        for entry, key in ((group, "accounts"), (alias, "models")):
            entry[key] = [v for v in entry[key] if not v.startswith("claude/")]
        if enabled:
            group["accounts"].append(grant(store))
            alias["models"].append(TARGET)
        after = encode(routing)
        if after == before:
            return False
        document["version"] = digest(after.encode())
        fd, temporary = tempfile.mkstemp(dir=path.parent)
        try:
            with os.fdopen(fd, "w") as f:
                f.write(encode(document))
                f.flush()
                os.fsync(f.fileno())
            os.replace(temporary, path)
        except BaseException:
            os.unlink(temporary)
            raise
        return True


if __name__ == "__main__":
    if sys.argv[1:] not in (["on"], ["off"]):
        raise SystemExit("usage: fallback.py on|off")
    changed = switch(sys.argv[1] == "on")
    print(f"Claude fallback {sys.argv[1]}" + ("" if changed else ", already set"))
