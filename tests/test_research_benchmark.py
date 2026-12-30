"""Offline negative controls. No external benchmarks or held-out scores required."""

from collections import Counter
import json
from pathlib import Path
import pytest

from benchmarks.research.check_split import inventory
from benchmarks.research.corpus import Case, Packet, partition, read_public, synthetic
from benchmarks.research.run import verify
from benchmarks.research.scoring import answer_score, estimate, latency, ranking


def test_locked_protocol_and_synthetic_split():
    assert verify()["version"] == 1
    dev, held = list(synthetic("dev")), list(synthetic("held"))
    first, second = inventory(dev), inventory(held)
    assert all(not values & second[k] for k, values in first.items())
    for packets, n in [(dev, 12), (held, 8)]:
        counts = Counter(case.category for p in packets for case in p.cases)
        assert counts == dict(
            fact=n * 2,
            calculation=n * 2,
            historical=n * 2,
            revision=n,
            ambiguous=n * 3 // 2,
            edge=n * 3 // 2,
        )
    assert partition("MMM") == partition("3M")
    with pytest.raises(ValueError):
        inventory(dev + dev)
    with pytest.raises(ValueError):
        inventory([Packet("x", "y", {}, [Case("q", "f", "what?", ("a",))])])


def test_changed_edition_fails_closed(tmp_path: Path):
    (tmp_path / "fin").write_text(json.dumps([]))
    with pytest.raises(ValueError, match="edition"):
        read_public(tmp_path, "fin")


def test_top_three_counts_distinct_records_and_penalizes_missing_evidence():
    result = ranking(["bad", "a", "a", "b", "c"], ("a", "b", "c"))
    assert result["precision"] == result["recall"] == 2 / 3
    assert result["mrr"] == 0.5
    assert result["ndcg"] == pytest.approx(0.53072127)
    assert ranking([], ["a"])["recall"] == 0
    with pytest.raises(ValueError):
        ranking([], [])


def test_numeric_grounding_requires_exact_unit_and_all_sources():
    case = Case("x", "calculation", "change?", ("a", "b"), 2.5, "%")
    links = {"a": "https://a.test", "b": "https://b.test"}

    def score(value=2.5, unit="%", links_used=None):
        return answer_score(
            case,
            "answered",
            value,
            unit,
            list(links.items()) if links_used is None else links_used,
            links,
        )

    assert score(2.504)["grounded"] == 1
    assert score(2.506)["numeric"] == score(unit="USD")["numeric"] == 0
    assert score(links_used=[])["citation_precision"] is None
    partial = score(links_used=[("a", links["a"]), ("b", links["a"])])
    assert partial["grounded"] == 0
    assert partial["citation_coverage"] == partial["citation_precision"] == 0.5
    blank = Case("x", "ambiguous", "how much?", ())
    assert answer_score(blank, "disabled", None, None, [], {})["abstained"] == 0
    assert answer_score(blank, "insufficient_evidence", None, None, [], {})["abstained"] == 1


def test_cluster_bootstrap_is_seeded_and_latency_uses_nearest_rank():
    sample = [("a", 0), ("a", 1), ("b", 1)]
    result = estimate(sample)
    assert result == estimate(sample)
    assert result["clusters"] == 2 and result["point"] == 2 / 3
    assert result["ci95"] == [0.5, 1]
    assert estimate([]) is None
    assert latency(list(range(1, 21)))["p95_ms"] == 19


def test_diagnostics_and_split_digests():
    import hashlib
    from benchmarks.research.run import HERE

    for name, expected in json.loads((HERE / "diagnostics.json").read_text()).items():
        assert hashlib.sha256((HERE / name).read_bytes()).hexdigest() == expected


def test_real_index_and_api_measure_disabled_chat(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from financial_ai.api import create_app
    from benchmarks.research.evaluate import retrieve

    app = create_app(tmp_path / "development.db")
    monkeypatch.setattr(app.state.qa, "provider", None)
    with TestClient(app) as client:
        result = retrieve(app, client, [next(synthetic("dev"))])
    assert result["metrics"]["recall"]["n"] == 7
    assert result["questions"] == 10
    assert result["statuses"] == {"disabled": 10}
    assert result["metrics"]["citation_precision"] is None
    assert result["metrics"]["grounded"]["point"] == 0
