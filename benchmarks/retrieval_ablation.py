"""Matched development retrieval experiments. No chat, downloads or held-out mode."""

import json
import re
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from time import perf_counter
from statistics import median

from financial_ai.retrieval.ranking import LocalVectors

from benchmarks.research.corpus import public, synthetic
from benchmarks.research.evaluate import NOW, create_app, index_packet
from benchmarks.research.run import ROOT, verify
from benchmarks.research.scoring import estimate, ranking
from financial_ai.retrieval.index import chunks


def variants(index, scope, cases, size, timings):
    def find(q, k=12, **options):
        hits, warnings = index.search(q, **scope, limit=k, rerank_results=False, **options)
        assert not warnings
        return hits

    if size != 1200:
        for case in cases:
            yield case, f"chars{size}", find(case.question)
        return
    with closing(sqlite3.connect(index.path)) as db:
        records = [
            json.loads(row[0])
            for row in db.execute(
                "SELECT metadata FROM chunk_scope s JOIN chunks c ON c.id=s.id WHERE run_id=? ORDER BY fts_rowid",
                (str(scope["run_id"]),),
            )
        ]
    lookup = {r["id"]: r for r in records}
    vectors = LocalVectors(records)
    for case in cases:
        q = case.question
        hits = find(q)
        yield case, "bm25", hits
        yield case, "depth4", find(q, 4)
        yield case, "depth24", find(q, 24)
        parts = [p.strip() for p in re.split(r"[?;]|\band\b", q) if p.strip()][:3]
        yield (
            case,
            "split",
            [h for part in parts for h in find(part, 12 // len(parts))] if len(parts) > 1 else hits,
        )
        yield case, "unique_text", unique(hits)
        yield case, "lsa", [lookup[i] for i in vectors.search(q, 12)]
        yield case, "rrf", find(q, hybrid=True)
        # Warm both methods, alternate order and verify deterministic passage order.
        arms = ["lexical_coverage", "rerank"]
        first = {}
        for repeat in range(4):
            for name in arms:
                start = perf_counter()
                ranked, warnings = index.search(q, **scope, limit=12, hybrid=name == "rerank")
                elapsed = (perf_counter() - start) * 1000
                assert not warnings
                if repeat:
                    assert ranked == first[name]
                    timings[name].append(elapsed)
                else:
                    first[name] = ranked
                    yield case, name, ranked
            arms.reverse()


def unique(hits):
    seen = set()
    for hit in hits:
        if hit["content_hash"] not in seen:
            seen.add(hit["content_hash"])
            yield hit


def experiment(packets):
    rows = defaultdict(dict)
    timings = defaultdict(list)
    with TemporaryDirectory() as temp:
        for size in (1200, 600, 2400):
            app = create_app(Path(temp) / f"run{size}.db")
            assert app.state.qa.provider is None
            for number, packet in enumerate(packets):
                with patch("financial_ai.retrieval.index.chunks", lambda s: chunks(s, size)):
                    ticker, run, keys, _, _ = index_packet(app, packet, number)
                scope = dict(ticker=ticker, run_id=run, as_of=NOW)
                cases = [case for case in packet.cases if case.relevant]
                for case, name, hits in variants(app.state.qa.index, scope, cases, size, timings):
                    rows[name][(packet.group, case.key)] = ranking(
                        [keys[h["evidence_id"]] for h in hits], case.relevant
                    )
    results = {}
    for name, arm in rows.items():
        assert arm.keys() == rows["bm25"].keys()
        results[name] = {
            metric: estimate([(k[0], v[metric]) for k, v in arm.items()])
            for metric in ("precision", "recall", "mrr", "ndcg")
        }
        if name in timings:
            samples = sorted(timings[name])
            results[name]["warm_ms"] = {
                "n": len(samples),
                "median": median(samples),
                "p95": samples[int(0.95 * len(samples))],
            }
        ref = "rrf" if name == "rerank" else "bm25"
        results[name]["delta_recall"] = estimate(
            [(k[0], v["recall"] - rows[ref][k]["recall"]) for k, v in arm.items()]
        )
    return results


if __name__ == "__main__":
    verify()
    data = list(public(ROOT / "data/runtime/research/public", "dev"))
    output = {}
    for source in ("synthetic", "fin", "tat", "fb"):
        packets = (
            list(synthetic("dev"))
            if source == "synthetic"
            else [p for p in data if p.source == source]
        )
        output[source] = experiment(packets)
        if output[source]["bm25"]["recall"]["n"] != (84 if source == "synthetic" else 30):
            raise ValueError("Incomplete development sample")
    print(json.dumps(output, indent=2))
