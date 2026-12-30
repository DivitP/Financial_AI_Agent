"""Locked scoring rules. Higher scores are better except latency and failure rates."""

from collections import defaultdict
from math import isclose, log2, ceil
from random import Random
from statistics import mean, median


def ranking(keys, relevant, k=3):
    """Score distinct evidence records. Passage duplicates consume candidate budget."""
    if not relevant:
        raise ValueError("Unanswerable cases have no ranking target")
    ranked = list(dict.fromkeys(keys))[:k]
    ranks = [i for i, key in enumerate(ranked, 1) if key in relevant]
    ideal = sum(1 / log2(i + 1) for i in range(1, min(k, len(relevant)) + 1))
    return {
        "precision": len(ranks) / k,
        "recall": len(ranks) / len(relevant),
        "mrr": 1 / ranks[0] if ranks else 0.0,
        "ndcg": sum(1 / log2(i + 1) for i in ranks) / ideal,
    }


def answer_score(case, status, value, unit, citations, authoritative):
    """Citations are (record key, URL) pairs resolved against the supplied packet."""
    if not case.relevant:
        return {
            "abstained": int(status == "insufficient_evidence" and not citations and value is None)
        }
    valid = [
        key
        for key, url in citations
        if key in case.relevant and key in authoritative and authoritative[key] == url
    ]
    correct = (
        status == "answered"
        and type(value) in (float, int)
        and unit == case.unit
        and isclose(value, case.value, abs_tol=0.005, rel_tol=0)
    )
    coverage = len(set(valid)) / len(case.relevant)
    return {
        "numeric": int(correct),
        "citation_coverage": coverage,
        "citation_precision": len(valid) / len(citations) if citations else None,
        "grounded": int(correct and coverage == 1 and len(valid) == len(citations)),
    }


def estimate(pairs, *, statistic=mean):
    """Percentile cluster bootstrap. Keep all questions from a sampled packet together."""
    groups = defaultdict(list)
    for key, x in pairs:
        groups[key].append(x)
    clusters = list(groups.values())
    if not clusters:
        return None
    rng = Random(1729)

    def evaluate(sample):
        return statistic([x for cluster in sample for x in cluster])

    result = {"n": sum(map(len, clusters)), "clusters": len(clusters), "point": evaluate(clusters)}
    if len(clusters) > 1:
        draws = sorted(evaluate(rng.choices(clusters, k=len(clusters))) for _ in range(1000))
        result["ci95"] = [draws[24], draws[974]]
    return result


def latency(values):
    return {
        "p50_ms": estimate(enumerate(values), statistic=median),
        "p95_ms": sorted(values)[ceil(len(values) * 0.95) - 1],
        "serial_per_second": 1000 / mean(values),
    }
