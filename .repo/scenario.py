import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

PATHS = ("src/", "testkit/measure.blood", "package.blood", "package.lock")
NODE = False
WORKLOAD = "Process startup and 1,000 added-line checks on a fixed patch"
SCENE = None
VERSION = "0.0.28"
DIGEST = "6722f48ec0407017595c0539682077132385607710f1657e3766884a6483365b"
PATCH = "@@ -1 +1,2 @@\n-old\n+one\n+two\n@@ -9 +10 @@\n-a\n+b\n"


def install():
    if shutil.which("blood"):
        return
    folder = Path(tempfile.mkdtemp())
    url = f"https://github.com/anomalyco/blood/releases/download/v{VERSION}/blood-{VERSION}-linux-x86_64.tar.gz"
    archive = folder / "blood.tar.gz"
    urllib.request.urlretrieve(url, archive)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Unexpected Blood archive")
    with tarfile.open(archive) as source:
        source.extractall(folder, filter="data")
    os.environ["PATH"] = str(next(folder.rglob("blood")).parent) + os.pathsep + os.environ["PATH"]


def prepare(root):
    if (root / "publish.py").exists():
        return [sys.executable, "-B", "-c",
                "import publish, sys\nfor _ in range(1000):\n assert 10 in publish.added_lines(sys.argv[1])", PATCH]
    workload = Path(__file__).resolve().parents[1] / "testkit" / "measure.blood"
    (root / "testkit").mkdir(exist_ok=True)
    shutil.copyfile(workload, root / "testkit" / workload.name)
    exe = root / "measure"
    subprocess.run(["blood","build","socrates.measure.main","-o",str(exe)],
                   cwd=root,check=True,env={**os.environ,"BLOOD_CPU":"x86-64"})
    return [str(exe),PATCH]
