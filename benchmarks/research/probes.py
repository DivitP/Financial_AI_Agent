"""Development diagnostics only. Execute against a specified source tree via PYTHONPATH."""

import json
import tempfile
from pathlib import Path
from time import perf_counter
from uuid import UUID

from financial_ai.analysis.fundamentals import analyze_financial_quality
from financial_ai.analysis.sec_periods import financial_periods
from financial_ai.api import create_app
from financial_ai.providers.sec import SecFilingCollector
from .corpus import Case, Packet
from .evaluate import NOW, index_packet
from .scoring import latency


def financial_probe():
    # Fixed raw fixture rather than deriving inputs from the implementation's supported tags.
    concepts = {}
    for tag, amount in {
        "Revenues": 1000,
        "GrossProfit": 390,
        "OperatingIncomeLoss": 250,
        "NetIncomeLoss": 200,
        "StockholdersEquity": 500,
        "AssetsCurrent": 600,
        "LiabilitiesCurrent": 200,
        "ShareBasedCompensation": 20,
        "PaymentsToAcquirePropertyPlantAndEquipment": 50,
        "NetCashProvidedByUsedInOperatingActivities": 300,
    }.items():
        entries = []
        for year, scale in [(2023, 0.8), (2024, 1)]:
            observation = dict(
                end=f"{year}-12-31",
                filed=f"{year + 1}-02-01",
                accn=f"fixture-{year}",
                form="10-K",
                val=int(amount * scale),
            )
            if tag not in {"StockholdersEquity", "AssetsCurrent", "LiabilitiesCurrent"}:
                observation["start"] = f"{year}-01-01"
            entries.append(observation)
        concepts[tag] = {"units": {"USD": entries}}
    facts = SecFilingCollector().xbrl_facts(UUID(int=1), {"facts": {"us-gaap": concepts}})
    periods = financial_periods([f.model_dump(mode="json") for f in facts])
    actual = analyze_financial_quality(periods)
    expected = {
        "revenue": 1000,
        "gross_margin": 0.39,
        "operating_margin": 0.25,
        "revenue_growth": 0.25,
        "current_ratio": 3,
        "roe": 200 / 450,
        "capex_to_revenue": 0.05,
        "stock_compensation_to_revenue": 0.02,
        "free_cash_flow": 250,
        "free_cash_flow_growth": 0.25,
    }
    return {
        "normalized": len(facts),
        "raw": 20,
        "matches": {k: k in actual and actual[k].value == v for k, v in expected.items()},
        "missing": [k for k in expected if k not in actual or not actual[k].available],
    }


def scale_probe(path):
    app = create_app(path)

    def add(number, text):
        packet = Packet(
            "synthetic", str(number), {"r": text}, [Case(str(number), "fact", "Revenue?", ("r",))]
        )
        ticker, run, keys, _, errors = index_packet(app, packet, number)
        if errors:
            raise RuntimeError("Invalid scale fixture")
        return ticker, run, keys

    ticker, run, keys = add(0, "Revenue from subscriptions.")
    results = {}
    for size, start in [(0, 0), (1000, 0), (10000, 1000)]:
        if size:
            add(
                size, "\n\n".join(f"Revenue from unrelated issuer {i}." for i in range(start, size))
            )
        timings = []
        for _ in range(22):
            before = perf_counter()
            hits, _ = app.state.qa.index.search(
                "Revenue", ticker=ticker, run_id=run, as_of=NOW, limit=4
            )
            timings.append((perf_counter() - before) * 1000)
            if len(hits) != 1 or hits[0]["evidence_id"] not in keys:
                raise RuntimeError("Isolation or target failure")
        results[size] = latency(timings[2:])
    return results


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        print(
            json.dumps(
                {"sec": financial_probe(), "scale": scale_probe(Path(directory) / "probe.db")},
                indent=2,
            )
        )
