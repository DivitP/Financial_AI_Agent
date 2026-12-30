"""Offline matched input evaluation, loaded only inside the isolated runner."""

import hashlib
import json
import logging
import platform
import tempfile
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5

from fastapi.testclient import TestClient

from financial_ai.api import create_app
from financial_ai.domain.models import AssetType, Evidence, EvidenceKind, Instrument, ResearchRun
from financial_ai.providers.synthetic import SyntheticCollector
from financial_ai.retrieval.index import SourceText
from financial_ai.workflow.local_worker import process_one
from financial_ai.workflow.pipeline import ResearchPipeline
from .corpus import public, synthetic
from .scoring import answer_score, estimate, latency, ranking

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def elapsed(start):
    return (time.perf_counter() - start) * 1000


def index_packet(app, packet, number):
    ticker = f"R{number}"
    run_id = uuid5(NAMESPACE_URL, "research-v1/" + packet.source + "/" + packet.cases[0].key)
    repo = app.state.repository
    instrument = Instrument(
        id=uuid5(run_id, "instrument"), symbol=ticker, asset_type=AssetType.EQUITY, currency="USD"
    )
    repo.add_instrument(instrument)
    repo.add_run(
        ResearchRun(
            id=run_id,
            instrument_id=instrument.id,
            requested_at=NOW,
            provider_config_version="offline-v1",
        )
    )
    keys = {}
    urls = {}
    rejected = []
    for key, text in packet.documents.items():
        ident = uuid5(run_id, key)
        url = f"https://benchmark.invalid/{ident}"
        evidence = Evidence(
            id=ident,
            run_id=run_id,
            provider=packet.source,
            kind=EvidenceKind.FILING,
            retrieved_at=NOW,
            locator=key,
            content_hash=hashlib.sha256(text.encode()).hexdigest(),
            excerpt=text,
            exact_url=url,
        )
        repo.add_evidence(evidence)
        keys[str(ident)] = key
        urls[key] = url
        try:
            app.state.qa.index.index(
                SourceText(
                    ticker=ticker,
                    run_id=run_id,
                    evidence_id=ident,
                    source_url=url,
                    kind="filing",
                    period="fixture",
                    published_at=NOW,
                    retrieved_at=NOW,
                    text=text,
                )
            )
        except ValueError as error:
            # Do not bypass quarantine or exclude failed targets from denominators.
            rejected.append((key, type(error).__name__))
    return ticker, run_id, keys, urls, rejected


def retrieve(app, client, packets):
    rows = []
    rejected = []
    documents = 0
    for number, packet in enumerate(packets):
        ticker, run_id, keys, urls, errors = index_packet(app, packet, number)
        documents += len(keys)
        rejected.extend((packet.cases[0].key, *error) for error in errors)
        for case in packet.cases:
            row = {"id": case.key, "group": packet.group, "category": case.category}
            if case.relevant:
                started = time.perf_counter()
                hits, _ = app.state.qa.index.search(
                    case.question, ticker=ticker, run_id=run_id, as_of=NOW, limit=12
                )
                row["search_ms"] = elapsed(started)
                row["ranked"] = [keys[hit["evidence_id"]] for hit in hits]
                row.update(ranking(row["ranked"], case.relevant))
            if packet.source == "synthetic":
                started = time.perf_counter()
                response = client.post(
                    f"/api/v1/research-runs/{run_id}/qa", json={"question": case.question}
                )
                response.raise_for_status()
                data = response.text.split("event: complete\ndata: ")[1]
                answer = json.loads(data)["answer"]
                row["qa_ms"] = elapsed(started)
                row["status"] = answer["status"]
                citations = [
                    (keys.get(c["citation"]["evidence_id"]), c["citation"]["url"])
                    for c in answer["claims"]
                ]
                row.update(
                    answer_score(
                        case,
                        answer["status"],
                        answer.get("value"),
                        answer.get("unit"),
                        citations,
                        urls,
                    )
                )
            rows.append(row)
    metrics = {
        metric: estimate((r["group"], r[metric]) for r in rows if r.get(metric) is not None)
        for metric in (
            "precision",
            "recall",
            "mrr",
            "ndcg",
            "numeric",
            "grounded",
            "citation_precision",
            "citation_coverage",
            "abstained",
        )
    }
    return {
        "questions": len(rows),
        "documents": documents,
        "rejected": rejected,
        "metrics": metrics,
        "statuses": dict(Counter(r["status"] for r in rows if "status" in r)),
        "timing": {
            k: latency([r[k] for r in rows if k in r])
            for k in ("search_ms", "qa_ms")
            if any(k in r for r in rows)
        },
        "rows": rows,
    }


class ReplayCollector(SyntheticCollector):
    def __init__(self, outage):
        super().__init__()
        self.outage = outage
        self.calls = []

    def collect(self, lane, run):
        self.calls.append(lane)
        if lane == self.outage:
            raise TimeoutError("offline outage")
        return super().collect(lane, run)


def workflow(app, client):
    rows = []
    for outage in [None] * 21 + list(ResearchPipeline.lanes):
        collector = ReplayCollector(outage)
        stages = {}

        def factory(repo, ident):
            pipeline = ResearchPipeline(repo, ident, collector, runtime=repo.database.path.parent)

            def timed(step):
                start = time.perf_counter()
                try:
                    pipeline(step)
                finally:
                    stages[step] = elapsed(start)

            return timed

        start = time.perf_counter()
        response = client.post("/api/v1/research-runs", json={"ticker": "AAPL"})
        response.raise_for_status()
        ident = UUID(response.json()["id"])
        job = process_one(app.state.runner, factory)
        if job.run_id != ident:
            raise RuntimeError("Wrong job")
        report = client.get(f"/api/v1/research-runs/{ident}/reports/latest")
        duration = elapsed(start)
        if report.status_code not in (200, 404):
            report.raise_for_status()
        data = report.json() if report.status_code == 200 else {}
        brief = json.dumps(data.get("decision_brief")).encode()
        sections = {s["title"]: s["findings"] for s in data.get("sections", [])}
        expected = set(ResearchPipeline.lanes) | {"technical", "fundamentals"}
        metrics = next(
            (
                json.loads(r["payload_json"])["metrics"]
                for r in app.state.repository.snapshots(ident)
                if r["lane"] == "fundamentals" and r["status"] == "completed"
            ),
            {},
        )
        # Independent arithmetic from SyntheticCollector version 1, issuer AAPL.
        targets = {
            "revenue": 1000000,
            "revenue_growth": 0.25,
            "gross_margin": 0.39,
            "operating_margin": 0.25,
            "current_ratio": 3,
            "capex_to_revenue": 0.05,
            "stock_compensation_to_revenue": 0.02,
            "roe": 200000 / 450000,
        }
        correct = sum(metrics.get(k, {}).get("value") == v for k, v in targets.items())
        rows.append(
            {
                "outage": outage,
                "status": job.status,
                "report": bool(data),
                "ms": duration,
                "calls": collector.calls,
                "stages_ms": stages,
                "brief": hashlib.sha256(brief).hexdigest(),
                "section_coverage": len(expected & sections.keys()) / len(expected),
                "metric_matches": correct,
                "expected_metrics": len(targets),
            }
        )
    warm = rows[1:21]
    return {
        "rows": rows,
        "first_ms": rows[0]["ms"],
        "warm": latency([r["ms"] for r in warm]),
        "failed": sum(r["status"] != "completed" for r in rows[:21]),
        "distinct_briefs": len({r["brief"] for r in rows[:21]}),
    }


def evaluate(directory):
    results = {
        "platform": platform.platform(),
        "python": platform.python_version(),
        "model": "disabled",
        "split": "dev",
        "model_calls": 0,
        "inference_cost_usd": 0,
    }
    with tempfile.TemporaryDirectory() as temp:
        for source in ["workflow", "synthetic", "fin", "tat", "fb"]:
            app = create_app(Path(temp) / f"{source}.db")
            logging.getLogger("financial_ai").setLevel(logging.WARNING)
            if app.state.qa.provider is not None:
                raise RuntimeError("Benchmark requires disabled chat")
            with TestClient(app) as client:
                if source == "workflow":
                    results[source] = workflow(app, client)
                else:
                    packets = (
                        synthetic("dev")
                        if source == "synthetic"
                        else (p for p in public(directory, "dev") if p.source == source)
                    )
                    results[source] = retrieve(app, client, packets)
                    expected = 120 if source == "synthetic" else 30
                    if results[source]["questions"] != expected:
                        raise RuntimeError(f"Incomplete {source} sample")
    return results
