"""Offline 2x2 routing and provider overlap experiment. Use a clean, model-disabled cwd."""

from collections import defaultdict
import json
import logging
from pathlib import Path
from statistics import median, mean
from tempfile import TemporaryDirectory
from time import perf_counter, sleep
from uuid import UUID

from fastapi.testclient import TestClient

from benchmarks.research.scoring import estimate
from benchmarks.research.run import verify, ROOT
from benchmarks.research.corpus import public, synthetic
from financial_ai.agents.planner import collection_plan, COLLECTION_LANES
from financial_ai.api import create_app
from financial_ai.providers.synthetic import SyntheticCollector
from financial_ai.workflow.local_worker import process_one
from financial_ai.workflow.pipeline import ResearchPipeline

# Expected sections are independent of the production router.
BASE = {"instrument", "quote"}
FIN = {"statements", "filings", "fundamentals"}
TECH = {"ohlcv", "technical"}
ALL = BASE | FIN | TECH | {"news"}
CASES = {
    "What is the latest price?": BASE,
    "Show annual revenue and gross margin": BASE | FIN,
    "Show the price trend and momentum": BASE | TECH,
    "Latest headlines": BASE | {"news"},
    "Compare revenue and recent news": BASE | FIN | {"news"},
    "What changed?": ALL,
}
ARMS = ("serial", "overlap", "routed", "both")


class Replay(SyntheticCollector):
    def __init__(self, parallel):
        super().__init__()
        self.parallel_news = parallel
        self.calls = []

    def collect(self, lane, run):
        self.calls.append(lane)
        # Fixed waits simulate independent I/O. No live requests.
        delay = {"news": 0.035, "filings": 0.020, "statements": 0.020}.get(lane)
        if delay:
            sleep(delay)
        return super().collect(lane, run)


def measure(app, client, arm, question, required):
    collector = Replay(arm in ("overlap", "both"))
    routed = arm in ("routed", "both")
    request = {"ticker": "AAPL"}
    if routed:
        request["research_question"] = question
    start = perf_counter()
    response = client.post("/api/v1/research-runs", json=request)
    response.raise_for_status()
    run = UUID(response.json()["id"])
    job = process_one(
        app.state.runner,
        lambda repo, ident: ResearchPipeline(
            repo, ident, collector, runtime=repo.database.path.parent
        ),
    )
    assert job.status == "completed" and job.run_id == run
    result = client.get(f"/api/v1/research-runs/{run}/reports/latest")
    result.raise_for_status()
    data = result.json()
    ms = 1000 * (perf_counter() - start)
    sections = {s["title"]: s["findings"] for s in data["sections"]}
    assert set(sections) == (required if routed else ALL)
    assert sorted(collector.calls) == sorted(set(sections) - {"technical", "fundamentals"})
    # Compare all requested findings including claims, filing inputs and resolved exact URLs.
    signature = json.dumps({k: sections[k] for k in required}, sort_keys=True)
    for key, url in data["evidence_links"].items():
        signature = signature.replace(key, url)
    assert all(
        e in data["evidence_links"]
        for findings in sections.values()
        for finding in findings
        for e in finding["evidence_ids"]
    )
    return {"ms": ms, "calls": len(collector.calls), "sections": len(required)}, signature


def experiment(app, client):
    rows = defaultdict(list)
    measure(app, client, "serial", "", ALL)
    for block in range(8):
        for i, (q, required) in enumerate(CASES.items()):
            signatures = set()
            offset = (block + i) % 4
            for name in ARMS[offset:] + ARMS[:offset]:
                row, signature = measure(app, client, name, q, required)
                rows[name].append({"block": block, "case": i, **row})
                signatures.add(signature)
            assert len(signatures) == 1, q
    result = {}
    for name, arm in rows.items():
        result[name] = dict(
            median_ms=estimate([(r["block"], r["ms"]) for r in arm], statistic=median),
            throughput=1000 / mean(r["ms"] for r in arm),
            calls=sum(r["calls"] for r in arm),
            checked_sections=sum(r["sections"] for r in arm),
        )
    for left, right in (
        ("serial", "overlap"),
        ("serial", "routed"),
        ("routed", "both"),
        ("serial", "both"),
    ):
        result[f"{right}_minus_{left}_ms"] = estimate(
            [(a["block"], b["ms"] - a["ms"]) for a, b in zip(rows[left], rows[right], strict=True)]
        )
    return {"summary": result, "rows": rows}


def routing_diagnostic():
    # These datasets do not supply gold plans. Report narrowing only, never accuracy.
    counts = defaultdict(lambda: dict(total=0, narrowed=0, without_statements=0))
    for packet in [*synthetic("dev"), *public(ROOT / "data/runtime/research/public", "dev")]:
        for case in packet.cases:
            lanes, _ = collection_plan({"research_question": case.question})
            row = counts[packet.source if case.relevant else "unanswerable"]
            row["total"] += 1
            row["narrowed"] += int(lanes != COLLECTION_LANES)
            row["without_statements"] += int("statements" not in lanes)
    return counts


if __name__ == "__main__":
    verify()
    with TemporaryDirectory() as tmp:
        app = create_app(Path(tmp) / "workflow.db")
        logging.getLogger("financial_ai").setLevel(logging.WARNING)
        assert app.state.qa.provider is None
        with TestClient(app) as client:
            print(
                json.dumps(
                    {**experiment(app, client), "scope_counts": routing_diagnostic()}, indent=2
                )
            )
