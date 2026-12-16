import hashlib
import json
import os
from pathlib import Path
import secrets
import time
import uuid


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write(path, value):
    with path.open("x") as f:
        json.dump(value, f)


def configure():
    os.umask(0o077)
    store = Path.home() / ".local/share/remuda/credentials"
    meta = json.loads((store / "codex/primary.meta.json").read_bytes())
    if meta["credsDigest"] != digest((store / "codex/primary.json").read_bytes()):
        raise RuntimeError("Account metadata is stale")
    account = "codex/" + digest(meta["accountId"].encode())
    rules = {
        "groups": [{"name": "ci", "accounts": [account]}],
        "policies": [{"name": "ocr", "accounts": [], "groups": ["ci"],
                      "useAuto": False, "requireQuota": False}],
        "projects": [],
        "aliases": [{"name": "ocr", "policy": "ocr", "models": ["codex/example-primary"]}],
        "unmatched": "deny",
    }
    version = digest(json.dumps(rules, separators=(",", ":")).encode())
    key = "rmd-scoped-" + secrets.token_urlsafe(32)
    (store / ".routing").mkdir(exist_ok=True)
    write(store / ".routing/rules.json", {"version": version, "routing": rules})
    (store / ".routing-enabled").touch()
    write(store / ".proxy.json", {
        "enabled": True, "port": 8317, "lan": False, "keys": [],
        "scopedKeys": [{"id": str(uuid.uuid4()), "name": "ocr", "key": key,
                        "created": time.time_ns() // 1_000_000,
                        "scope": {"policy": "ocr", "alias": "ocr"}}],
    })
    write(Path("private/config.json"), {
        "provider": "openai-responses",
        "providers": {"openai-responses": {
            "url": "http://127.0.0.1:8317/v1", "api_key": key, "model": "ocr",
        }},
    })


if __name__ == "__main__":
    configure()
