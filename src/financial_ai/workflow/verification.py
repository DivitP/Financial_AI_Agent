"""Reconstruct publication inputs from the run's content-addressed source records."""

from datetime import datetime, timedelta
import hashlib
import re
from math import isfinite
from uuid import UUID, uuid5

from financial_ai.agents.models import AgentFinding, FilingInput, NumericClaim
from financial_ai.agents.verifier import ClaimContradictionVerifier, VerifiableClaim
from financial_ai.analysis.fundamentals import analyze_financial_quality
from financial_ai.analysis.sec_periods import select_annual
from financial_ai.data.documents import document_text
from financial_ai.domain.models import MetricObservation
from financial_ai.providers.collected import CollectedLane


def check_timestamps_and_prices(lane, source, run):
    payload = source.payload
    if payload.get("symbol", run["symbol"]) != run["symbol"]:
        raise ValueError("Instrument mismatch")
    if source.published_at > source.retrieved_at:
        raise ValueError("Source not available at retrieval")
    if lane == "quote":
        stamp = (
            datetime.fromisoformat(payload["as_of"]) if "as_of" in payload else source.published_at
        )
        if stamp > source.retrieved_at or not payload.get("currency"):
            raise ValueError("Invalid quote metadata")
        prices = [payload["price"]]
    elif lane == "ohlcv":
        candles = payload["candles"]
        stamps = [datetime.fromisoformat(c["timestamp"]) for c in candles]
        if not stamps or stamps != sorted(set(stamps)) or stamps[-1] > source.retrieved_at:
            raise ValueError("Invalid market observation dates")
        prices = [c["close"] for c in candles]
    else:
        return
    if any(type(p) not in (int, float) or not isfinite(p) or p <= 0 for p in prices):
        raise ValueError("Invalid market price")


def checked_source(store, row, payload, as_of):
    artifact = row["raw_artifact_id"]
    if not artifact or not re.fullmatch(r"raw_[a-f0-9]{64}", artifact):
        raise ValueError("Missing source artifact")
    raw = store.read_bytes(artifact, suffix=".txt")
    if hashlib.sha256(raw).hexdigest() != artifact[4:]:
        raise ValueError("Source artifact changed")
    source = CollectedLane.model_validate_json(raw)
    if (
        row["id"] != payload["evidence_id"]
        or (row["source_tier"] == "synthetic") != (source.payload.get("synthetic") is True)
        or row["provider"] != source.provider
        or payload["provider"] != source.provider
        or row["exact_url"] != str(source.url)
        or payload["url"] != str(source.url)
        or datetime.fromisoformat(row["retrieved_at"]) != source.retrieved_at
        or datetime.fromisoformat(payload["retrieved_at"]) != source.retrieved_at
        or max(source.published_at, source.retrieved_at) > as_of
        or row["excerpt"] != document_text(source.text)
        or any(k not in payload or payload[k] != v for k, v in source.payload.items())
    ):
        raise ValueError("Source verification failed")
    return source


# Map each calculated output to its exact inputs (including prior-year denominators).
INPUTS = {
    "revenue": ("revenue",),
    "revenue_growth": ("revenue", "prior.revenue"),
    "gross_margin": ("gross_profit", "revenue"),
    "operating_margin": ("operating_income", "revenue"),
    "current_ratio": ("current_assets", "current_liabilities"),
    "roe": ("net_income", "equity", "prior.equity"),
    "capex_to_revenue": ("capex", "revenue"),
    "stock_compensation_to_revenue": ("stock_compensation", "revenue"),
    "free_cash_flow": ("operating_cash", "capex"),
    "free_cash_flow_growth": ("operating_cash", "capex", "prior.operating_cash", "prior.capex"),
}


def _inputs(annual, name):
    records = []
    for field in INPUTS[name]:
        index = -2 if field.startswith("prior.") else -1
        fact = annual.inputs[annual.periods[index].label][field.split(".")[-1]]
        records.append(
            FilingInput(
                tag=fact["tag"],
                period_start=fact.get("period_start"),
                period_end=fact["period_end"],
                accession_number=fact["accession_number"],
                filed_at=fact["filed_at"],
                accepted_at=fact.get("accepted_at"),
                form=fact["form"],
                value=str(fact["value"]),
                unit=fact["unit"],
            )
        )
    return records


def verified_financials(run, source, evidence_id, data, as_of):
    """Never render cached display strings. Recompute from the captured statement artifact."""
    facts = source.payload.get("facts", [])
    if data["evidence_id"] != str(evidence_id) or any(
        f.get("instrument_id", run["instrument_id"]) != run["instrument_id"] for f in facts
    ):
        raise ValueError("Wrong financial evidence scope")
    annual = select_annual(facts, as_of=source.retrieved_at)
    actual = analyze_financial_quality(annual.periods)
    saved = data["metrics"]
    if actual.keys() != saved.keys():
        raise ValueError("Incomplete financial snapshot")
    synthetic = source.payload.get("synthetic") is True
    prefix = "SYNTHETIC SAMPLE — " if synthetic else ""
    limitations = list(annual.warnings)
    if annual.periods:
        period = annual.periods[-1].label
        if (as_of.date() - datetime.fromisoformat(period).date()).days > 550:
            limitations.append(
                "Historical data only. Latest annual period is more than 550 days old."
            )
    else:
        period = "unavailable"
    findings = []
    missing = []
    for name, metric in actual.items():
        stored = saved[name]
        if (
            stored["unit"] != metric.unit
            or stored["display"] != metric.display()
            or stored["value"] != metric.value
        ):
            raise ValueError("Financial snapshot disagrees with source")
        if metric.value is None:
            missing.append(f"{name} ({metric.unavailable_reason})")
            continue
        inputs = _inputs(annual, name)
        numeric = NumericClaim(
            metric_name=name,
            value=stored["value"],
            unit=stored["unit"],
            evidence_id=evidence_id,
            period=period,
            inputs=inputs,
        )
        observed = source.retrieved_at
        reference = MetricObservation(
            id=uuid5(evidence_id, name),
            run_id=UUID(run["id"]),
            instrument_id=UUID(run["instrument_id"]),
            metric_name=name,
            value=metric.value,
            unit=metric.unit,
            provider=source.provider,
            observed_at=observed,
            evidence_id=evidence_id,
            period=period,
        )
        label = "Reported" if name == "revenue" else "Calculated"
        summary = f"{prefix}{label} {name.replace('_', ' ')} for year ended {period}: {metric.display()} ({source.provider}, USD inputs, as filed, retrieved {observed.isoformat()})."
        claim = VerifiableClaim(
            statement=summary,
            evidence_ids=[evidence_id],
            observed_at=observed,
            numeric_claims=[numeric],
        )
        result = ClaimContradictionVerifier().verify(
            [claim],
            [reference],
            as_of=as_of,
            max_age=timedelta.max if synthetic else timedelta(days=550),
        )
        if result.blocked:
            missing.append(f"{name} ({', '.join(result.blocked[0].reasons)})")
            continue
        notes = limitations.copy()
        if name.startswith("free_cash_flow"):
            notes.append(
                "Free cash flow uses operating cash flow less absolute purchases of property, plant and equipment."
            )
        findings.append(
            AgentFinding(
                summary=summary,
                evidence_ids=[evidence_id],
                numeric_claims=[numeric],
                limitations=notes,
            )
        )
    if missing:
        findings.append(
            AgentFinding(
                summary=prefix + "Unavailable annual metrics: " + "; ".join(missing),
                evidence_ids=[evidence_id],
                limitations=limitations,
            )
        )
    return findings
