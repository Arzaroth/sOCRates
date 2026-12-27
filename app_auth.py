import base64
import json
import subprocess
import time
from urllib.request import Request, urlopen

from policy import REPOS

APP_ID = 10001
INSTALLATION = 10002
BOT_USER_ID = 10003
KEY = "/run/secrets/ocr-app"
_cached = None


def is_bot(user):
    return user.get("id") == BOT_USER_ID


def is_publisher(user):
    return is_bot(user) or user["login"] == "example-owner"


def encode(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=")


def jwt():
    now = int(time.time())
    claims = {"iat": now - 60, "exp": now + 480, "iss": APP_ID}
    body = (
        encode(b'{"alg":"RS256","typ":"JWT"}')
        + b"."
        + encode(json.dumps(claims).encode())
    )
    signature = subprocess.check_output(
        ["openssl", "dgst", "-sha256", "-sign", KEY], input=body
    )
    return (body + b"." + encode(signature)).decode("ascii")


def token():
    global _cached
    if not _cached or time.monotonic() >= _cached[0]:
        request = Request(
            f"https://api.github.com/app/installations/{INSTALLATION}/access_tokens",
            data=json.dumps(
                {
                    "repositories": REPOS,
                    "permissions": {
                        "actions": "read",
                        "pull_requests": "write",
                        "statuses": "write",
                    },
                }
            ).encode(),
            headers={
                "Authorization": "Bearer " + jwt(),
                "X-GitHub-Api-Version": "2026-03-10",
                "Content-Type": "application/json",
            },
        )
        with urlopen(request, timeout=30) as response:
            value = json.load(response)["token"]
        _cached = (time.monotonic() + 3000, value)
    return _cached[1]
