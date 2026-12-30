"""Execute the frozen harness against a fresh export of the original Git tree."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
from datetime import UTC, datetime

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = "7c0f3e00bbf8f132f514cd8bfb9557baaad8df97"


def verify():
    manifest = json.loads((HERE / "freeze.json").read_text())
    for name, digest in manifest["files"].items():
        if hashlib.sha256((HERE / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Frozen benchmark changed: {name}")
    return manifest


def main():
    manifest = verify()
    runtime = ROOT / "data/runtime/research"
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        archive = work / "baseline.tar"
        subprocess.run(
            ["git", "archive", "--format=tar", f"--output={archive}", BASE], cwd=ROOT, check=True
        )
        with tarfile.open(archive) as source:
            source.extractall(work, filter="data")
        # External evaluation code lives alongside, never inside, the exported package.
        shutil.copytree(HERE, work / "audit_v1", ignore=shutil.ignore_patterns("__pycache__"))
        result = work / "results.json"
        program = """
import sys,json,pathlib
root=pathlib.Path.cwd()
sys.path[:0]=[str(root/"src"),str(root)]
from audit_v1.evaluate import evaluate
import financial_ai,settings
assert pathlib.Path(financial_ai.__file__).is_relative_to(root/"src")
assert pathlib.Path(settings.__file__).parent==root
(root/"results.json").write_text(json.dumps(evaluate(pathlib.Path(sys.argv[1]))))
"""
        env = {
            k: os.environ[k] for k in ("PATH", "HOME", "TMPDIR", "SYSTEMROOT") if k in os.environ
        }
        env.update(API_REQUESTS_PER_MINUTE="10000", MPLCONFIGDIR=str(work / "mpl"))
        subprocess.run(
            [sys.executable, "-I", "-c", program, str(runtime / "public")],
            cwd=work,
            env=env,
            check=True,
        )
        data = json.loads(result.read_text())
        data.update(
            baseline=BASE,
            freeze=manifest,
            lock_sha256=hashlib.sha256((work / "uv.lock").read_bytes()).hexdigest(),
        )
        output = runtime / datetime.now(UTC).strftime("baseline-%Y%m%dT%H%M%S%fZ.json")
        with output.open("x") as stream:
            json.dump(data, stream, indent=2)
        print(output)


if __name__ == "__main__":
    main()
