"""Bounded, citation-validated Q&A. Model output is validated before publication."""

import asyncio
import json
import re
from contextlib import closing
from datetime import UTC, datetime, date
from uuid import UUID

from pydantic import AwareDatetime, field_validator, BaseModel, ConfigDict, Field

from financial_ai.llm.contracts import ChatProvider
from financial_ai.retrieval.context import prepare_prompt
from financial_ai.retrieval.index import ResearchIndex, SourceKind, safe_text
from financial_ai.data.documents import document_text
from financial_ai.quotas import Quotas, active_quotas, complete_chat


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=3, max_length=1000)

    as_of: AwareDatetime | None = None
    period_end: date | None = None
    kind: SourceKind | None = None
    passages_only: bool = False
    hybrid: bool = False

    @field_validator("as_of")
    @classmethod
    def available_cutoff(cls, value):
        if value and value > datetime.now(UTC):
            raise ValueError("Evidence cutoff cannot be in the future")
        return value


class CitedSpan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    chunk_id: str = Field(min_length=1)
    quote: str = Field(min_length=1, max_length=1200)


class DraftAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    spans: list[CitedSpan] = Field(max_length=6)


class AnswerRejected(ValueError):
    pass


class ResearchQA:
    def __init__(
        self,
        index: ResearchIndex,
        provider: ChatProvider | None = None,
        *,
        max_prompt_bytes: int = 12288,
    ):
        self.max_prompt_bytes = max_prompt_bytes
        self.index, self.provider = index, provider

    async def answer(self, run_id: UUID, ticker: str, question: str | Question) -> dict:
        quotas = active_quotas() or Quotas(self.index.sources)
        with quotas.context(run_id):
            return await self._answer(
                run_id,
                ticker,
                question if isinstance(question, Question) else Question(question=question),
            )

    async def _answer(self, run_id: UUID, ticker: str, request: Question) -> dict:
        now = request.as_of or datetime.now(UTC)
        question = request.question
        queries = [q.strip() for q in re.split(r"[?;]|\band\b", question) if q.strip()][:3]
        context: dict[str, dict[str, str]] = {}
        warnings: list[str] = []
        for query in queries:
            hits, notices = await asyncio.to_thread(
                self.index.search,
                query,
                ticker=ticker,
                run_id=run_id,
                as_of=now,
                limit=12,
                kind=request.kind,
                period=request.period_end.isoformat() if request.period_end else None,
                hybrid=request.hybrid,
            )
            warnings.extend(notices)
            for hit in hits[:4]:
                if len(context) < 8:
                    context[hit["id"]] = hit
        # Recheck authoritative evidence before sending any context to a model.
        with closing(self.index.sources.connect()) as db:
            rows = db.execute(
                "SELECT id, exact_url, retrieved_at, provider, locator, raw_artifact_id "
                "FROM evidence WHERE run_id=?",
                (str(run_id),),
            ).fetchall()
            snapshots = db.execute(
                "SELECT lane, status, payload_json FROM research_snapshots WHERE run_id=?",
                (str(run_id),),
            ).fetchall()
        active = {
            row["lane"]: json.loads(row["payload_json"]).get("evidence_id")
            for row in snapshots
            if row["status"] == "completed" and row["payload_json"]
        }
        evidence = {
            r["id"]: r
            for r in rows
            if datetime.fromisoformat(r["retrieved_at"]) <= now
            and (not r["raw_artifact_id"] or active.get(r["locator"]) == r["id"])
        }
        context = {
            key: r
            for key, r in context.items()
            if r["ticker"] == ticker
            and r["run_id"] == str(run_id)
            and r["evidence_id"] in evidence
            and evidence[r["evidence_id"]]["exact_url"] == r["source_url"]
        }
        # Recheck old indexes and metadata too; rejected chunks never reach the model.
        for key, record in list(context.items()):
            try:
                safe_text(json.dumps(record, ensure_ascii=False))
                document_text(json.dumps(record, ensure_ascii=False))
                context[key] = {**record, "text": document_text(record["text"])}
            except ValueError:
                del context[key]
                warnings.append("Untrusted document quarantined; evidence coverage is reduced.")
        result: dict = {
            "status": "insufficient_evidence",
            "claims": [],
            "message": "Insufficient evidence to answer this question from this research run.",
            "as_of": now.isoformat(),
            "filters": request.model_dump(
                mode="json", exclude={"question", "as_of"}, exclude_none=True
            ),
            "warnings": list(dict.fromkeys(warnings)),
        }
        if not context:
            return result

        def cited(source, quote):
            return {
                "text": quote,
                "citation": {
                    "chunk_id": source["id"],
                    "evidence_id": source["evidence_id"],
                    "url": source["source_url"],
                    "section": source["section"],
                    "excerpt": source["text"],
                    "period": source["period"],
                    "kind": source["kind"],
                    "published_at": source["published_at"],
                    "retrieved_at": source["retrieved_at"],
                    "provider": evidence[source["evidence_id"]]["provider"],
                },
            }

        if request.passages_only:
            result.update(
                status="passages",
                message="Search matches only. Verify relevance and filing vintage in the source.",
                claims=[cited(row, row["text"]) for row in context.values()],
            )
            return result
        if self.provider is None:
            result["message"] = (
                "Answer generation is disabled. Configure Groq or a local model to ask questions."
            )
            result["status"] = "disabled"
            return result
        messages = prepare_prompt(question, list(context.values()))
        size = sum(len(m.content.encode("utf-8")) for m in messages)
        if size > self.max_prompt_bytes:
            result.update(
                status="context_limit",
                message="The complete evidence exceeds the prompt budget. Narrow the source or period, or find passages without a model.",
            )
            return result
        response = await asyncio.wait_for(
            complete_chat(self.provider, messages, token_budget=1500), timeout=45
        )
        result["inference"] = {
            "model": response.model,
            "provider": response.provider,
            "input_tokens": response.input_tokens,
            "output_tokens": response.output_tokens,
            "prompt_bytes": size,
            "passages": len(context),
        }
        try:
            draft = DraftAnswer.model_validate_json(response.content)
            claims = []
            for span in draft.spans:
                source = context.get(span.chunk_id)
                if source is None or span.quote not in source["text"] or not span.quote.strip():
                    raise ValueError("unsupported quote or citation")
                claims.append(cited(source, span.quote))
        except ValueError:
            raise AnswerRejected("Answer failed citation validation.") from None
        if claims:
            result.update(
                status="answered",
                claims=claims,
                message="Source excerpts relevant to your question.",
            )
        return result
