"""Annual USD facts with explicit vintages and source locators."""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from math import isfinite
from typing import Any

from financial_ai.analysis.fundamentals import FinancialPeriod, StatementValue
from financial_ai.domain.sec_concepts import BALANCE, TAGS


@dataclass
class AnnualFacts:
    periods: list[FinancialPeriod]
    inputs: dict[str, dict[str, dict]]
    warnings: list[str]


def _timestamp(value: str) -> datetime:
    stamp = datetime.fromisoformat(value)
    return stamp.astimezone(UTC) if stamp.tzinfo else stamp.replace(tzinfo=UTC)


def select_annual(facts, *, as_of: datetime | None = None) -> AnnualFacts:
    if as_of is not None and as_of.utcoffset() is None:
        raise ValueError("Annual cutoff requires a timezone")
    grouped: dict[str, dict[str, list[dict]]] = {}
    warnings: set[str] = set()
    by_tag = {tag: name for name, tags in TAGS.items() for tag in tags}
    for fact in facts:
        field_name = by_tag.get(fact["tag"])
        synthetic = fact["form"] == "SYNTHETIC-ANNUAL" and fact.get("synthetic") is True
        if (
            not field_name
            or fact["unit"] != "USD"
            or not (
                synthetic
                or (
                    fact["form"] in {"10-K", "10-K/A"}
                    and fact.get("taxonomy", "us-gaap") == "us-gaap"
                )
            )
        ):
            continue
        end_date = date.fromisoformat(fact["period_end"])
        start = fact.get("period_start")
        if field_name in BALANCE:
            if start:
                continue
        elif not start or not 330 <= (end_date - date.fromisoformat(start)).days <= 380:
            continue
        filed = _timestamp(fact["filed_at"])
        accepted = fact.get("accepted_at")
        available = max(filed, _timestamp(accepted)) if accepted else filed
        if end_date > filed.date() or (
            as_of
            and (
                available > as_of or (not accepted and filed.date() == as_of.astimezone(UTC).date())
            )
        ):
            warnings.add("Excluded future facts or same-day filings without acceptance times.")
            continue
        if not isfinite(float(fact["value"])):
            raise ValueError("Non-finite statement amount")
        grouped.setdefault(end_date.isoformat(), {}).setdefault(field_name, []).append(fact)
    ends = sorted(end for end, group in grouped.items() if "revenue" in group)[-3:]
    periods: list[FinancialPeriod] = []
    inputs: dict[str, dict[str, dict]] = {}
    for end in ends:
        if (
            periods
            and not 330
            <= (date.fromisoformat(end) - date.fromisoformat(periods[-1].label)).days
            <= 380
        ):
            periods.clear()
            warnings.add("Nonconsecutive annual periods. Prior-year comparisons withheld.")
        selected = inputs[end] = {}
        for name, options in grouped[end].items():
            latest = max(_timestamp(f["filed_at"]) for f in options)
            candidates = [f for f in options if _timestamp(f["filed_at"]) == latest]
            if len({(f.get("period_start"), Decimal(str(f["value"]))) for f in candidates}) > 1:
                warnings.add(f"Conflicting {name} facts for {end}. Value withheld.")
                continue
            chosen = min(
                candidates,
                key=lambda f: (TAGS[name].index(f["tag"]), f.get("accession_number", "")),
            )
            if chosen["form"] == "10-K/A" or any(
                Decimal(str(f["value"])) != Decimal(str(chosen["value"])) for f in options
            ):
                warnings.add(f"Amended or revised {name} for {end}. Latest eligible filing used.")
            selected[name] = chosen
        fields: dict[str, Any] = {}
        for name, fact in list(selected.items()):
            if (
                name not in BALANCE
                and name != "revenue"
                and fact.get("period_start") != selected.get("revenue", {}).get("period_start")
            ):
                warnings.add(f"Unmatched fiscal period for {name} at {end}. Value withheld.")
                del selected[name]
            elif name != "operating_cash":
                fields[name] = StatementValue(float(fact["value"]), "usd")
        if "operating_cash" in selected and "capex" in selected:
            cash = Decimal(str(selected["operating_cash"]["value"]))
            capex = Decimal(str(selected["capex"]["value"]))
            fields["free_cash_flow"] = StatementValue(float(cash - abs(capex)), "usd")
        periods.append(FinancialPeriod(end, **fields))
    return AnnualFacts(periods, inputs, sorted(warnings))


def financial_periods(facts, *, as_of: datetime | None = None):
    return select_annual(facts, as_of=as_of).periods
