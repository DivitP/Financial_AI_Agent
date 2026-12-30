"""Offline specialist dispatch on identical, already normalized synthetic observations."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from itertools import chain
import json
from statistics import median
from time import perf_counter
from uuid import UUID, uuid5

from financial_ai.agents.fundamental import FundamentalAnalystNode
from financial_ai.agents.technical import TechnicalObservation, TechnicalQuantAnalystNode
from financial_ai.agents.models import AgentFinding, NumericClaim
from financial_ai.analysis.fundamentals import analyze_financial_quality
from financial_ai.analysis.sec_periods import select_annual
from financial_ai.analysis.technical import PricePoint, TechnicalRegime, analyze_technical_regime
from financial_ai.domain.models import MetricObservation
from financial_ai.providers.synthetic import SyntheticCollector, AS_OF, record_id
from benchmarks.research.scoring import estimate


@dataclass(frozen=True)
class Context:
    run: UUID
    financial: tuple[MetricObservation, ...]
    technical: tuple[TechnicalObservation, ...]
    regime: TechnicalRegime


def packet(symbol):
    run = record_id(symbol, "run")
    collector = SyntheticCollector()
    facts = collector.collect("statements", {"symbol": symbol}).payload["facts"]
    metrics = analyze_financial_quality(select_annual(facts, as_of=AS_OF).periods)
    financial = tuple(
        MetricObservation(
            id=uuid5(run, name),
            run_id=run,
            instrument_id=record_id(symbol, "instrument"),
            metric_name=name,
            value=m.value,
            unit=m.unit,
            observed_at=AS_OF,
            provider="synthetic-v1",
            evidence_id=record_id(symbol, "statements"),
        )
        for name, m in metrics.items()
        if name in {"gross_margin", "revenue_growth"}
    )
    candles = collector.collect("ohlcv", {"symbol": symbol}).payload["candles"]
    regime = analyze_technical_regime(
        [PricePoint(datetime.fromisoformat(c["timestamp"]), c["close"]) for c in candles]
    )
    technical = tuple(
        TechnicalObservation(
            name=name,
            value=getattr(regime, name),
            unit="USD",
            evidence_id=record_id(symbol, "ohlcv"),
        )
        for name in ("short_average", "long_average")
    )
    return Context(run, financial, technical, regime)


def generalist(ctx):
    claims = [
        NumericClaim(
            metric_name=m.metric_name, value=m.value, unit=m.unit, evidence_id=m.evidence_id
        )
        for m in ctx.financial
    ]
    claims.extend(
        NumericClaim(metric_name=m.name, value=m.value, unit=m.unit, evidence_id=m.evidence_id)
        for m in ctx.technical
    )
    return AgentFinding(
        summary="Reported and historical metrics.",
        numeric_claims=claims,
        evidence_ids=list(dict.fromkeys(m.evidence_id for m in claims)),
    )


def specialist(task):
    ctx, domain = task
    if domain == "financial":
        return FundamentalAnalystNode().analyze(ctx.run, list(ctx.financial))
    t = ctx.regime
    return TechnicalQuantAnalystNode().analyze(
        regime=t.regime, trend=t.trend, momentum=t.momentum, observations=list(ctx.technical)
    )


def experiment():
    arms = ["single", "specialists", "parallel", "routed"]
    timings = {name: [] for name in arms}
    calls = dict.fromkeys(arms, 0)
    total = 0
    with ThreadPoolExecutor(max_workers=2) as pool:
        for i, symbol in enumerate(("AAPL", "MSFT", "NVDA"), 1):
            ctx = packet(symbol)
            expected = {
                "gross_margin": (0.39, "percent", record_id(symbol, "statements")),
                "revenue_growth": (0.25, "percent", record_id(symbol, "statements")),
                "short_average": (100 * i + 57, "USD", record_id(symbol, "ohlcv")),
                "long_average": (100 * i + 49.5, "USD", record_id(symbol, "ohlcv")),
            }
            domains = ("financial", "technical")
            for topics in (domains[:1], domains[1:], domains):
                names = set(
                    chain.from_iterable(
                        (
                            ("gross_margin", "revenue_growth")
                            if topic == "financial"
                            else ("short_average", "long_average")
                        )
                        for topic in topics
                    )
                )
                for repeat in range(101):
                    for arm in arms:
                        start = perf_counter()
                        if arm == "single":
                            results = [generalist(ctx)]
                        else:
                            tasks = [(ctx, d) for d in (topics if arm == "routed" else domains)]
                            dispatch = pool.map if arm == "parallel" else map
                            results = list(dispatch(specialist, tasks))
                        selected = {
                            c.metric_name: (c.value, c.unit, c.evidence_id)
                            for result in results
                            for c in result.numeric_claims
                            if c.metric_name in names
                        }
                        elapsed = (perf_counter() - start) * 1e6
                        assert selected == {n: expected[n] for n in names}, (selected, expected)
                        if repeat:
                            timings[arm].append((repeat, elapsed))
                            calls[arm] += len(results)
                    arms = arms[1:] + arms[:1]
                    if repeat:
                        total += len(names)
    return {
        arm: dict(
            calls=calls[arm], checked_claims=total, median_us=estimate(times, statistic=median)
        )
        for arm, times in timings.items()
    }


if __name__ == "__main__":
    print(json.dumps(experiment(), indent=2))
