import os
import socket
import socketserver
import sys
import time
from pathlib import Path

SOCKET = "/dispatch/scan.sock"


def trigger():
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(2400)
        client.connect(SOCKET)
        if client.recv(64) != b"ok":
            raise SystemExit("Scan failed. Check publisher logs.")
        print("Checked all six repositories.")


def scan(manual):
    import controller

    os.environ["GITHUB_EVENT_NAME"] = "workflow_dispatch" if manual else "schedule"
    try:
        controller.main()
    except (*controller.SCAN_ERRORS, SystemExit) as exc:
        print("Scan failed", type(exc).__name__, getattr(exc, "code", ""), flush=True)
        return b"error"
    return b"ok"


class Manual(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.sendall(scan(True))


def serve():
    os.umask(0o077)
    os.environ["OCR_GITHUB_TOKEN"] = Path("/run/secrets/publisher").read_text().strip()
    Path(SOCKET).unlink(missing_ok=True)
    with socketserver.UnixStreamServer(SOCKET, Manual) as server:
        os.chmod(SOCKET, 0o666)
        deadline = 0
        while True:
            if time.monotonic() >= deadline:
                scan(False)
                deadline = time.monotonic() + 60
            server.timeout = max(0, deadline - time.monotonic())
            server.handle_request()


if __name__ == "__main__":
    if sys.argv[1:] == ["serve"]:
        serve()
    else:
        trigger()
