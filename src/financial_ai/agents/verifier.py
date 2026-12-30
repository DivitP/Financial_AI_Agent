"""Deterministic claim checks that block unsupported research-report content."""

from __future__ import annotations

from datetime import datetime, timedelta
from enum import Enum
from math import isfinite
from uuid import UUID

from pydantic import Field, model_validator

from financial_ai.agents.models import AgentModel, NumericClaim
from financial_ai.domain.models import MetricObservation


class ArithmeticOperation(str, Enum):
    ADD = "add"
    SUBTRACT = "subtract"
    MULTIPLY = "multiply"
    DIVIDE = "divide"


class ArithmeticAssertion(AgentModel):
    left: float
    right: float
    operation: ArithmeticOperation
    result: float

    def is_correct(self) -> bool:
        expected = {
            ArithmeticOperation.ADD: self.left + self.right,
            ArithmeticOperation.SUBTRACT: self.left - self.right,
            ArithmeticOperation.MULTIPLY: self.left * self.right,
            ArithmeticOperation.DIVIDE: self.left / self.right if self.right else None,
        }[self.operation]
        return expected is not None and abs(expected - self.result) < 1e-9


class VerifiableClaim(AgentModel):
    statement: str = Field(min_length=1)
    evidence_ids: list[UUID] = Field(min_length=1)
    observed_at: datetime
    numeric_claims: list[NumericClaim] = Field(default_factory=list)
    arithmetic: ArithmeticAssertion | None = None
    certainty: float | None = Field(default=None, ge=0, le=1)
    out_of_sample_validation: str | None = None

    @model_validator(mode="after")
    def certainty_requires_validation(self) -> "VerifiableClaim":
        if self.certainty is not None and not self.out_of_sample_validation:
            raise ValueError("claim certainty requires out-of-sample validation")
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() is None:
            raise ValueError("observed_at must include a timezone offset")
        return self


class BlockedClaim(AgentModel):
    statement: str
    reasons: list[str] = Field(min_length=1)


class VerificationResult(AgentModel):
    approved: list[VerifiableClaim]
    blocked: list[BlockedClaim]


class ClaimContradictionVerifier:
    """Approves only cited, current, unit-matched, non-contradictory claims."""

    def verify(
        self,
        claims: list[VerifiableClaim],
        metrics: list[MetricObservation],
        *,
        as_of: datetime,
        max_age: timedelta = timedelta(days=30),
    ) -> VerificationResult:
        if as_of.utcoffset() is None or max_age < timedelta(0):
            raise ValueError("Invalid verification cutoff or age")
        source_by_key: dict[tuple, MetricObservation] = {}
        values: dict[tuple, set[float]] = {}

        def comparison(item):
            return (
                item.run_id,
                item.instrument_id,
                item.metric_name,
                item.period or item.observed_at,
                item.unit,
            )

        for item in metrics:
            key = (item.metric_name, item.evidence_id, item.period)
            if key in source_by_key and source_by_key[key] != item:
                raise ValueError("Ambiguous observation identity")
            source_by_key[key] = item
            if timedelta(0) <= as_of - item.observed_at <= max_age:
                values.setdefault(comparison(item), set()).add(item.value)
        evidence_ids = {
            item.evidence_id
            for item in metrics
            if timedelta(0) <= as_of - item.observed_at <= max_age
        }
        approved: list[VerifiableClaim] = []
        blocked: list[BlockedClaim] = []
        for claim in claims:
            reasons: list[str] = []
            if not set(claim.evidence_ids).issubset(evidence_ids):
                reasons.append("missing citation")
            if claim.observed_at > as_of:
                reasons.append("future information")
            elif as_of - claim.observed_at > max_age:
                reasons.append("stale information")
            if claim.arithmetic and not claim.arithmetic.is_correct():
                reasons.append("arithmetic mismatch")
            for numeric in claim.numeric_claims:
                if numeric.evidence_id not in claim.evidence_ids:
                    reasons.append("uncited numeric input")
                source = source_by_key.get(
                    (numeric.metric_name, numeric.evidence_id, numeric.period)
                )
                if source is None:
                    reasons.append(f"unsupported metric {numeric.metric_name}")
                elif not isfinite(source.value) or (source.value, source.unit) != (
                    numeric.value,
                    numeric.unit,
                ):
                    reasons.append(f"unit or value mismatch for {numeric.metric_name}")
                elif source.observed_at > as_of:
                    reasons.append("future source metric")
                elif as_of - source.observed_at > max_age:
                    reasons.append(f"stale source metric {numeric.metric_name}")
                if source and len(values.get(comparison(source), set())) > 1:
                    reasons.append(f"contradictory source values for {numeric.metric_name}")
            if reasons:
                blocked.append(
                    BlockedClaim(statement=claim.statement, reasons=list(dict.fromkeys(reasons)))
                )
            else:
                approved.append(claim)
        return VerificationResult(approved=approved, blocked=blocked)
