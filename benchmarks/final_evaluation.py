"""One paired v1 holdout run. Consume saved results for subsequent analysis."""

from datetime import UTC, datetime
import hashlib
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
from time import perf_counter

CANDIDATE = "2215a9bfd4e581b50da8351299ac7d6af0b81751"
FREEZE = "dde05315dbc9de19d8b32a945a30a7f022c8ff3b"
LOCK = "2cceed19f0b9448db030a0bbaa420a4aa3cc0b75a62f6d027009ce22e45e0e5f"


def run_arm(directory, output):
    # Fresh isolated interpreter, archived application and unchanged v1 functions.
    root = Path.cwd()
    sys.path[:0] = [str(root / "src"), str(root)]
    import financial_ai
    import settings
    from benchmarks.research.evaluate import (
        TestClient,
        create_app,
        public,
        retrieve,
        synthetic,
        workflow,
    )
    from benchmarks.research.probes import financial_probe

    assert Path(financial_ai.__file__).is_relative_to(root / "src")
    assert Path(settings.__file__).parent == root
    data = {"model": "disabled", "split": "held", "model_calls": 0}
    for source in ("workflow", "synthetic", "fin", "tat", "fb"):
        app = create_app(root / f"{source}.db")
        logging.getLogger("financial_ai").setLevel(logging.WARNING)
        if app.state.qa.provider is not None:
            raise RuntimeError("Model must be disabled")
        with TestClient(app) as client:
            if source == "workflow":
                data[source] = workflow(app, client)
            else:
                packets = (
                    synthetic("held")
                    if source == "synthetic"
                    else (p for p in public(directory, "held") if p.source == source)
                )
                data[source] = retrieve(app, client, packets)
    data["sec"] = financial_probe()
    output.write_text(json.dumps(data, indent=2))


def paired(original, candidate):
    from benchmarks.research.scoring import estimate

    result = {}
    for source in ("synthetic", "fin", "tat", "fb"):
        a, b = original[source], candidate[source]
        expected = 80 if source == "synthetic" else 20
        if any(arm["questions"] != expected or len(arm["rows"]) != expected for arm in (a, b)):
            raise ValueError("Incomplete split")
        pairs = list(zip(a["rows"], b["rows"], strict=True))
        if any((x["id"], x["group"]) != (y["id"], y["group"]) for x, y in pairs):
            raise ValueError("Case mismatch")
        result[source] = {
            metric: estimate(
                (x["group"], y[metric] - x[metric])
                for x, y in pairs
                if x.get(metric) is not None and y.get(metric) is not None
            )
            for metric in a["metrics"]
        }
    return result


def main():
    from benchmarks.research.check_split import inspect
    from benchmarks.research.run import BASE, HERE, ROOT, verify

    started = perf_counter()
    runtime = ROOT / "data/runtime/research"
    output = runtime / "final-v1"
    subprocess.run(
        ["git", "diff", "--exit-code", FREEZE, "--", "benchmarks/research"], cwd=ROOT, check=True
    )
    verify()
    if inspect(runtime / "public") != json.loads((HERE / "splits.json").read_text()):
        raise ValueError("Split mismatch")
    if output.exists():
        raise FileExistsError(f"Reserved evaluation already started. Inspect {output}")
    env = {k: os.environ[k] for k in ("PATH", "HOME", "TMPDIR", "SYSTEMROOT") if k in os.environ}
    env["API_REQUESTS_PER_MINUTE"] = "10000"
    arms = {"original": BASE, "candidate": CANDIDATE}
    metadata = dict(
        revisions=arms,
        freeze=FREEZE,
        start=datetime.now(UTC).isoformat(),
        python=sys.version,
        lock=LOCK,
    )
    with tempfile.TemporaryDirectory() as temp:
        for name, revision in arms.items():
            root = Path(temp) / name
            root.mkdir()
            for ref, files in [
                (revision, ["src", "settings.py", "uv.lock"]),
                (FREEZE, ["benchmarks"]),
            ]:
                archive = Path(temp) / "archive.tar"
                subprocess.run(
                    ["git", "archive", f"--output={archive}", ref, *files], cwd=ROOT, check=True
                )
                with tarfile.open(archive) as bundle:
                    bundle.extractall(root, filter="data")
            if hashlib.sha256((root / "uv.lock").read_bytes()).hexdigest() != LOCK:
                raise ValueError("Unmatched dependencies")
        output.mkdir()
        (output / "manifest.json").write_text(json.dumps(metadata, indent=2))
        runs = []
        for name in arms:
            root = Path(temp) / name
            target = output / f"{name}.json"
            subprocess.run(
                [sys.executable, "-I", __file__, str(runtime / "public"), str(target)],
                cwd=root,
                env=dict(env, MPLCONFIGDIR=str(root / "mpl")),
                check=True,
            )
            runs.append(json.loads(target.read_text()))
    summary = paired(*runs)
    (output / "summary.json").write_text(
        json.dumps(dict(paired=summary, seconds=perf_counter() - started), indent=2)
    )
    print(output)


if __name__ == "__main__":
    if sys.flags.isolated and len(sys.argv) == 3:
        run_arm(Path(sys.argv[1]), Path(sys.argv[2]))
    else:
        main()
