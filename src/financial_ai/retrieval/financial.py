"""Searchable projections of already collected evidence. Keep filing vintages distinct."""

from datetime import UTC, date, datetime
from decimal import Decimal

from financial_ai.domain.sec_concepts import TAGS
from financial_ai.providers.collected import CollectedLane
from financial_ai.retrieval.index import SourceText

_LABELS = {tag: name.replace("_", " ") for name, tags in TAGS.items() for tag in tags}


def lane_sources(lane, run, evidence_id, source: CollectedLane, text: str) -> list[SourceText]:
    if lane == "ohlcv":
        return []
    common = dict(
        ticker=run["symbol"],
        run_id=run["id"],
        evidence_id=evidence_id,
        source_url=source.url,
        retrieved_at=source.retrieved_at,
    )
    if lane != "statements" or "facts" not in source.payload:
        kind = {"news": "article", "filings": "filing", "statements": "statement"}.get(lane, lane)
        period = "as retrieved"
        if lane == "quote":
            policy = source.payload.get("adjustment_policy", "unknown")
            text += (
                f"\nPrice unit {source.payload['currency']} per share. Adjustment policy {policy}."
            )
        if lane == "filings" and source.payload.get("items"):
            latest = source.payload["items"][0]
            if latest.get("report_date") and latest.get("url") == str(source.url):
                period = latest["report_date"]
        return [
            SourceText(
                **common, kind=kind, period=period, published_at=source.published_at, text=text
            )
        ]

    passages = []
    for fact in source.payload["facts"]:
        if str(fact.get("instrument_id", run["instrument_id"])) != str(run["instrument_id"]):
            raise ValueError("Statement instrument mismatch")
        end = date.fromisoformat(fact["period_end"])
        filed = datetime.fromisoformat(fact["filed_at"])
        if not filed.tzinfo:
            filed = filed.replace(tzinfo=UTC)
        accepted = fact.get("accepted_at")
        published = max(filed, datetime.fromisoformat(accepted)) if accepted else filed
        if (
            end > filed.date()
            or published > source.retrieved_at
            or (not accepted and filed.date() >= source.retrieved_at.astimezone(UTC).date())
        ):
            continue
        if not Decimal(str(fact["value"])).is_finite():
            raise ValueError("Invalid amount")
        tag = fact["tag"]
        label = _LABELS.get(tag, tag)
        period = f"{fact['period_start']} to {end}" if fact.get("period_start") else f"at {end}"
        notice = "Synthetic sample. " if source.payload.get("synthetic") is True else ""
        body = (
            f"# {label} · {end}\n{notice}{run['symbol']} {label} ({fact['taxonomy']}:{tag}) "
            f"= {fact['value']} {fact['unit']} for period {period}. "
            f"{fact['form']} accession {fact['accession_number']}, filed {fact['filed_at']}, "
            f"accepted {accepted or 'unknown'}. As filed, no adjustments. Later filings may revise this figure."
        )
        passages.append(
            SourceText(
                **common, kind="statement", period=str(end), published_at=published, text=body
            )
        )
    return passages
