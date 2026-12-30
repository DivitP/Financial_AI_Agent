"""Evidence-first worker assembly, shared by local and Redis execution."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from contextvars import copy_context
import hashlib
import json
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid5, NAMESPACE_URL

from financial_ai.providers.collected import CollectedLane

from financial_ai.agents.planner import COLLECTION_LANES, collection_plan
from financial_ai.agents.models import AgentFinding, NumericClaim
from financial_ai.analysis.technical import PricePoint, analyze_technical_regime
from financial_ai.domain.models import Evidence, EvidenceKind, SourceTier
from financial_ai.reporting import EvidenceBackedReportComposer, EvidenceLink
from financial_ai.retrieval.index import ResearchIndex
from financial_ai.retrieval.financial import lane_sources
from financial_ai.storage.artifacts import FileSystemArtifactStore
from financial_ai.workflow.failures import failure_reason
from financial_ai.workflow.verification import (
    checked_source,
    verified_financials,
    check_timestamps_and_prices,
)


class ResearchPipeline:
    lanes = COLLECTION_LANES

    def __init__(self, repository, run_id, collector, *, runtime: Path):
        self.repository, self.run_id, self.collector = repository, run_id, collector
        self.run = repository.get_run(run_id)
        if self.run is None:
            raise KeyError("Unknown research run")
        self.planned, self.reason = collection_plan(json.loads(self.run["scope_json"]))
        self.artifacts = FileSystemArtifactStore(runtime / "artifacts")
        self.index = ResearchIndex(
            repository.database,
            runtime / "research.index.db"
            if repository.database.postgres
            else repository.database.path.with_suffix(".index.db"),
        )

    def __call__(self, step):
        {"collect": self.collect, "analyze": self.analyze, "report": self.report}[step]()

    def _fetch(self, lane):
        from financial_ai.quotas import current_quotas

        current_quotas().charge("calls")
        return CollectedLane.model_validate(self.collector.collect(lane, self.run))

    def collect(self):
        # Always join in-flight work before releasing the job lease.
        with ExitStack() as stack:
            self._collect(stack)

    def _collect(self, stack):
        from financial_ai.data.documents import document_text
        from financial_ai.observability import observe

        prior = {
            r["lane"] for r in self.repository.snapshots(self.run_id) if r["status"] == "completed"
        }
        pending = [lane for lane in self.planned if lane not in prior]
        news = None
        for lane in pending:
            if self.repository.get_run(self.run_id)["status"] == "cancelled":
                return
            if self.run["asset_type"] == "etf" and lane in {"filings", "statements"}:
                self.repository.upsert_snapshot(
                    self.run_id,
                    lane,
                    "completed",
                    {
                        "status": "not_applicable",
                        "limitations": [
                            "Corporate financial statement collection is not applicable to ETF research."
                        ],
                    },
                )
                continue
            if (
                lane in {"filings", "statements"}
                and news is None
                and "news" in pending
                and getattr(self.collector, "parallel_news", False)
            ):
                pool = stack.enter_context(ThreadPoolExecutor(max_workers=1))
                news = pool.submit(copy_context().run, self._fetch, "news")
            try:
                with observe("node", lane):
                    source = (
                        news.result() if lane == "news" and news is not None else self._fetch(lane)
                    )
                    if (
                        news is not None
                        and self.repository.get_run(self.run_id)["status"] == "cancelled"
                    ):
                        return
                    check_timestamps_and_prices(lane, source, self.run)
                    if max(source.published_at, source.retrieved_at) > datetime.now(UTC):
                        raise ValueError("Future source timestamp")
                    if lane == "instrument" and source.payload.get("asset_type") in {
                        "equity",
                        "etf",
                    }:
                        asset = source.payload["asset_type"]
                        exchange = source.payload.get("exchange", "")
                        ident = str(
                            uuid5(NAMESPACE_URL, f"{self.run['symbol']}:{asset}:{exchange}")
                        )
                        with self.repository.database.transaction() as db:
                            db.execute(
                                "INSERT INTO instruments(id,symbol,asset_type,name,exchange,currency) VALUES (?,?,?,?,?,?) ON CONFLICT(symbol,asset_type,exchange) DO NOTHING",
                                (
                                    ident,
                                    self.run["symbol"],
                                    asset,
                                    source.payload.get("name"),
                                    exchange,
                                    source.payload["currency"],
                                ),
                            )
                            saved = db.execute(
                                "SELECT id FROM instruments WHERE symbol=? AND asset_type=? AND exchange=?",
                                (self.run["symbol"], asset, exchange),
                            ).fetchone()
                            db.execute(
                                "UPDATE research_runs SET instrument_id=? WHERE id=?",
                                (saved["id"], str(self.run_id)),
                            )
                        self.run = self.repository.get_run(self.run_id)
                    # External content must pass the untrusted-document boundary before indexing.
                    text = document_text(source.text)
                    checksum = hashlib.sha256(text.encode()).hexdigest()
                    artifact = self.artifacts.put_text(source.model_dump_json(), category="raw")
                    evidence_id = uuid5(self.run_id, f"{lane}:{source.url}:{artifact}")
                    evidence = Evidence(
                        id=evidence_id,
                        run_id=self.run_id,
                        provider=source.provider,
                        kind=EvidenceKind.MARKET_DATA
                        if lane in {"quote", "ohlcv"}
                        else EvidenceKind.DATASET,
                        retrieved_at=source.retrieved_at,
                        locator=lane,
                        content_hash=checksum,
                        excerpt=text,
                        raw_artifact_id=artifact,
                        exact_url=source.url,
                        source_tier=SourceTier.SYNTHETIC
                        if source.payload.get("synthetic") is True
                        else SourceTier.OFFICIAL
                        if source.provider == "sec"
                        else SourceTier.REPUTABLE,
                    )
                    self.repository.add_evidence(evidence)
                    projections = lane_sources(lane, self.run, evidence_id, source, text)
                    warnings = self.index.index_many(projections)
                    if lane == "statements" and len(projections) < len(
                        source.payload.get("facts", [])
                    ):
                        warnings.append("Some statement dates could not be verified for search.")
                    payload = {
                        **source.payload,
                        "provider": source.provider,
                        "retrieved_at": source.retrieved_at.isoformat(),
                        "evidence_id": str(evidence_id),
                        "url": str(source.url),
                        "limitations": source.limitations + warnings,
                    }
                    self.repository.upsert_snapshot(self.run_id, lane, "completed", payload)
            except Exception as error:
                if self.repository.get_run(self.run_id)["status"] == "cancelled":
                    return
                self.repository.upsert_snapshot(
                    self.run_id, lane, "failed", None, failure_reason(error)
                )
        # Partial outputs remain inspectable. A report must not hide failed coverage.
        rows = self.repository.snapshots(self.run_id)
        if not any(r["lane"] == "quote" and r["status"] == "completed" for r in rows):
            raise RuntimeError("Quote collection failed; retained other lane evidence")

    def analyze(self):
        from financial_ai.analysis.sec_periods import select_annual
        from financial_ai.analysis.fundamentals import analyze_financial_quality

        rows = {r["lane"]: r for r in self.repository.snapshots(self.run_id)}
        statements = rows.get("statements")
        if statements and statements["status"] == "completed":
            data = json.loads(statements["payload_json"])
            if data.get("status") == "not_applicable":
                data = None
        else:
            data = None
        if data:
            annual = select_annual(
                data.get("facts", []), as_of=datetime.fromisoformat(data["retrieved_at"])
            )
            metrics = analyze_financial_quality(annual.periods)
            self.repository.upsert_snapshot(
                self.run_id,
                "fundamentals",
                "completed",
                {
                    "metrics": {
                        name: {**asdict(metric), "display": metric.display()}
                        for name, metric in metrics.items()
                    },
                    "evidence_id": data["evidence_id"],
                    "limitations": [
                        "Latest eligible annual USD facts only. Missing metrics are not estimated.",
                        *annual.warnings,
                    ],
                    "synthetic": data.get("synthetic", False),
                },
            )
        row = rows.get("ohlcv")
        if row and row["status"] == "completed":
            payload = json.loads(row["payload_json"])
            points = [
                PricePoint(datetime.fromisoformat(c["timestamp"]), c["close"], c.get("volume"))
                for c in payload.get("candles", [])
            ]
            result = analyze_technical_regime(points)
            self.repository.upsert_snapshot(
                self.run_id,
                "technical",
                "completed",
                {
                    **asdict(result),
                    "evidence_id": payload["evidence_id"],
                    "limitations": [
                        "Descriptive historical indicators, not a trading signal or forecast."
                    ],
                    "synthetic": payload.get("synthetic", False),
                },
            )
            # Persist the chart before the report captures its immutable snapshot manifest.
            import io
            from matplotlib.figure import Figure

            figure = Figure(figsize=(7, 3))
            axis = figure.subplots()
            axis.plot([p.timestamp for p in points], [p.close for p in points])
            title = (
                "SYNTHETIC SAMPLE - " if payload.get("synthetic") else ""
            ) + "Historical closing prices"
            axis.set(
                title=title,
                ylabel=payload.get("currency", "Currency unavailable"),
                xlabel="Observation date",
            )
            figure.autofmt_xdate()
            figure.tight_layout()
            image = io.BytesIO()
            figure.savefig(image, format="png")
            artifact_id = self.artifacts.put_bytes(
                image.getvalue(), category="charts", suffix=".png"
            )
            self.repository.upsert_snapshot(
                self.run_id,
                "charts",
                "completed",
                {
                    "synthetic": payload.get("synthetic", False),
                    "charts": [
                        {
                            "artifact_id": artifact_id,
                            "title": title,
                            "evidence_ids": [payload["evidence_id"]],
                            "adjustment_policy": payload.get("adjustment_policy", "unknown"),
                            "as_of": payload.get("as_of", "unknown"),
                        }
                    ],
                },
            )

    def report(self):
        from contextlib import closing

        snapshots = self.repository.snapshots(self.run_id)
        as_of = datetime.now(UTC)
        failures = sorted(r["lane"] for r in snapshots if r["status"] == "failed")
        loaded = {
            r["lane"]: json.loads(r["payload_json"])
            for r in snapshots
            if r["status"] == "completed"
        }
        with closing(self.repository.database.connect()) as db:
            records = {
                r["id"]: r
                for r in db.execute(
                    "SELECT * FROM evidence WHERE run_id=?", (str(self.run_id),)
                ).fetchall()
            }
        sections: dict[str, list[AgentFinding]] = {}
        links = []
        evidence = []
        # Only the active snapshot for each lane belongs in this report version.
        # Order by research relevance, independent of run IDs and collection timing.
        for lane in ("quote", "statements", "ohlcv", "filings", "news", "instrument"):
            payload = loaded.get(lane)
            if not payload or payload.get("status") == "not_applicable":
                continue
            row = records[payload["evidence_id"]]
            if row["locator"] != lane:
                raise ValueError("Wrong evidence lane")
            source = checked_source(self.artifacts, row, payload, as_of)
            check_timestamps_and_prices(lane, source, self.run)
            evidence.append(row)
            ident = UUID(row["id"])
            links.append(EvidenceLink(evidence_id=ident, exact_url=row["exact_url"]))
            prefix = "SYNTHETIC SAMPLE — " if row["source_tier"] == "synthetic" else ""
            notes = list(source.limitations)
            if lane in {"quote", "ohlcv"} and as_of - source.published_at > timedelta(days=7):
                notes.append("Historical market data. Observation is more than seven days old.")
            if failures:
                notes.append("Unavailable lanes: " + ", ".join(failures))
            numbers = []
            if lane == "quote":
                payload = source.payload
                numbers = [
                    NumericClaim(
                        metric_name="price",
                        value=payload["price"],
                        unit=f"{payload['currency']} per share",
                        evidence_id=ident,
                        period=payload.get("as_of", source.published_at.isoformat()),
                    )
                ]
                text = f"{self.run['symbol']} price {payload['price']} {payload['currency']} per share, as of {payload.get('as_of', source.published_at.isoformat())} ({source.provider}, {payload.get('adjustment_policy', 'adjustment unknown')})."
            elif lane == "statements":
                text = "Annual statement inputs. See fundamentals for verified values and source records."
            elif lane == "ohlcv":
                text = f"Historical prices from {source.provider} through {source.published_at.isoformat()} ({payload.get('currency', 'currency unavailable')} per share, {payload.get('adjustment_policy', 'adjustment unknown')})."
            else:
                text = row["excerpt"][:1500]
            sections[lane] = [
                AgentFinding(
                    summary=prefix + text,
                    evidence_ids=[ident],
                    limitations=notes,
                    numeric_claims=numbers,
                )
            ]
            if lane == "statements" and "fundamentals" in loaded:
                sections["fundamentals"] = verified_financials(
                    self.run, source, ident, loaded["fundamentals"], as_of
                )
            if lane == "ohlcv" and "technical" in loaded:
                data = loaded["technical"]
                if data["evidence_id"] != str(ident):
                    raise ValueError("Technical source mismatch")
                result = analyze_technical_regime(
                    [
                        PricePoint(
                            datetime.fromisoformat(c["timestamp"]), c["close"], c.get("volume")
                        )
                        for c in source.payload.get("candles", [])
                    ]
                )
                if any(data[k] != v for k, v in asdict(result).items()):
                    raise ValueError("Technical snapshot mismatch")
                summary = f"Historical technical conditions: {result.trend}; momentum {result.momentum}; regime {result.regime}."
                sections["technical"] = [
                    AgentFinding(
                        summary=prefix + summary,
                        evidence_ids=[ident],
                        limitations=notes + ["Descriptive historical indicators only."],
                    )
                ]
        order = (
            "quote",
            "fundamentals",
            "technical",
            "filings",
            "news",
            "instrument",
            "statements",
            "ohlcv",
        )
        sections = {name: sections[name] for name in order if name in sections}
        composer = EvidenceBackedReportComposer()
        mode = (
            "synthetic"
            if evidence and all(r["source_tier"] == "synthetic" for r in evidence)
            else "live"
            if evidence
            and all(
                r["provider"] in {"yahoo", "sec", "rss"} and r["source_tier"] != "synthetic"
                for r in evidence
            )
            else "unknown"
        )
        previous = self.repository.latest_report(self.run_id)
        report = composer.compose(
            run_id=self.run_id,
            sections=sections,
            evidence_links=links,
            as_of=as_of,
            version=int(previous["version"]) + 1 if previous else 1,
            model_config={
                "composer": "verified-pipeline-v2",
                "llm": "disabled",
                "research_mode": mode,
                "collection_lanes": ", ".join(self.planned),
                "routing_reason": self.reason,
            },
        )
        composer.persist(report, self.repository)
        if failures:
            raise RuntimeError("Research coverage incomplete; partial report and evidence retained")


def handler(repository, run_id):
    from settings import get_settings
    from financial_ai.providers.live import LiveCollector

    settings = get_settings()
    if not settings.enable_live_research:
        raise ValueError("Set ENABLE_LIVE_RESEARCH=true and SEC_USER_AGENT before live research")
    runtime = (
        settings.persist_dir / "scaled"
        if repository.database.postgres
        else repository.database.path.parent
    )
    return ResearchPipeline(repository, run_id, LiveCollector(settings), runtime=runtime)
