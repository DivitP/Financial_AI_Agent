"""Alternate original and current source on the frozen model-disabled development tasks."""

from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

from benchmarks.research.run import BASE, HERE, ROOT, verify


def compare():
    protocol = verify()
    runtime = ROOT / "data/runtime/research"
    output = runtime / datetime.now(UTC).strftime("paired-%Y%m%dT%H%M%S%fZ")
    output.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as scratch:
        base = Path(scratch) / "original"
        current = Path(scratch) / "candidate"
        archive = Path(scratch) / "source.tar"
        subprocess.run(
            ["git", "archive", f"--output={archive}", BASE, "src", "settings.py", "uv.lock"],
            cwd=ROOT,
            check=True,
        )
        with tarfile.open(archive) as source:
            source.extractall(base, filter="data")
        shutil.copytree(ROOT / "src", current / "src", ignore=shutil.ignore_patterns("__pycache__"))
        for filename in ("settings.py", "uv.lock"):
            shutil.copyfile(ROOT / filename, current / filename)
        if (current / "uv.lock").read_bytes() != (base / "uv.lock").read_bytes():
            raise ValueError("Use matched dependencies for both arms")
        for root in (current, base):
            digest = hashlib.sha256()
            for path in sorted(root.rglob("*")):
                if path.is_file():
                    digest.update(str(path.relative_to(root)).encode())
                    digest.update(hashlib.sha256(path.read_bytes()).digest())
            shutil.copytree(HERE, root / "audit_v1", ignore=shutil.ignore_patterns("__pycache__"))
            (output / f"{root.name}.json").write_text(
                json.dumps(
                    dict(protocol=protocol, source_sha256=digest.hexdigest(), reference=BASE),
                    indent=2,
                )
            )
        env = {
            k: os.environ[k] for k in ("PATH", "HOME", "TMPDIR", "SYSTEMROOT") if k in os.environ
        }
        env["API_REQUESTS_PER_MINUTE"] = "10000"
        for pair in range(3):
            for root in (base, current) if pair % 2 == 0 else (current, base):
                result = output / f"{pair}-{root.name}.json"
                print(result, flush=True)
                with tempfile.TemporaryDirectory() as work:
                    subprocess.run(
                        [
                            sys.executable,
                            "-I",
                            "-B",
                            "-c",
                            """
import json,sys,pathlib
root=pathlib.Path(sys.argv[1])
sys.path[:0]=[str(root/"src"),str(root)]
from audit_v1.evaluate import evaluate
from audit_v1.probes import financial_probe
import financial_ai,settings
assert pathlib.Path(financial_ai.__file__).is_relative_to(root/"src")
assert pathlib.Path(settings.__file__).parent==root
data=evaluate(pathlib.Path(sys.argv[2]))
data["sec"]=financial_probe()
pathlib.Path(sys.argv[3]).write_text(json.dumps(data,indent=2))
""",
                            str(root),
                            str(runtime / "public"),
                            str(result),
                        ],
                        env=dict(env, MPLCONFIGDIR=work),
                        cwd=work,
                        check=True,
                    )


if __name__ == "__main__":
    compare()
