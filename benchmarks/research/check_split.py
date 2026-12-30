"""Structural split validation only. Never retrieves, runs a model or scores holdout."""

import hashlib
import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from .corpus import ISSUERS, public, synthetic
from .run import ROOT, verify


def fingerprint(packets):
    data = json.dumps([asdict(p) for p in packets], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(data.encode()).hexdigest()


def inventory(packets):
    groups = set()
    questions = set()
    ids = set()
    documents = set()
    for packet in packets:
        groups.add(ISSUERS.get(packet.group, packet.group))
        documents.update(t for t in packet.documents.values() if len(t) > 100)
        for case in packet.cases:
            if case.key in ids or not set(case.relevant) <= packet.documents.keys():
                raise ValueError("Duplicate case or missing evidence")
            ids.add(case.key)
            questions.add(case.question.strip().lower())
    return {"groups": groups, "questions": questions, "ids": ids, "long_documents": documents}


def inspect(directory: Path):
    inventories = []
    results = {}
    for split in ("dev", "held"):
        packets = [*synthetic(split), *public(directory, split)]
        inventories.append(inventory(packets))
        counts = Counter(p.source for p in packets for _ in p.cases)
        results[split] = {"counts": dict(counts), "sha256": fingerprint(packets)}
    for key, values in inventories[0].items():
        if values & inventories[1][key]:
            raise ValueError(f"Split overlap in {key}")
    return results


if __name__ == "__main__":
    verify()
    expected = json.loads(Path(__file__).with_name("splits.json").read_text())
    results = inspect(ROOT / "data/runtime/research/public")
    if results != expected:
        raise ValueError("Packet selection or contents changed")
    print(json.dumps(results, indent=2))
