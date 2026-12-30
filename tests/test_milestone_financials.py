"""Development controls for filing selection, verification and durable publication."""

from datetime import UTC, datetime, timedelta
import json
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import pytest

from benchmarks.research.probes import financial_probe
from financial_ai.agents.models import NumericClaim
from financial_ai.agents.verifier import ClaimContradictionVerifier, VerifiableClaim
from financial_ai.analysis.sec_periods import select_annual
from financial_ai.api import create_app
from financial_ai.domain.models import MetricObservation
from financial_ai.workflow.local_worker import process_one
from financial_ai.workflow.synthetic import handler


NOW = datetime(2026, 2, 1, 15, tzinfo=UTC)


def fact(tag="Revenues", value=100, **extra):
    return dict(
        dict(
            tag=tag,
            value=value,
            unit="USD",
            period_start="2025-01-01",
            period_end="2025-12-31",
            form="10-K",
            filed_at="2026-01-15",
            accession_number="original",
        ),
        **extra,
    )


def test_raw_companyfacts_to_metrics():
    result = financial_probe()
    assert result["normalized"] == result["raw"] == 20
    assert all(result["matches"].values())


def test_cutoff_aliases_revisions_and_ambiguous_values():
    amendment = fact(
        "SalesRevenueNet",
        120,
        form="10-K/A",
        accession_number="revision",
        filed_at="2026-02-01",
        accepted_at="2026-02-01T11:00:00-05:00",
    )
    for later in [
        amendment,
        dict(amendment, accepted_at=None),
        dict(amendment, filed_at="2026-03-01"),
    ]:
        early = select_annual([fact(), later], as_of=NOW)
        assert early.inputs["2025-12-31"]["revenue"]["value"] == 100 and early.warnings
    late = select_annual([fact(), amendment], as_of=NOW + timedelta(hours=2))
    assert late.inputs["2025-12-31"]["revenue"]["value"] == 120
    assert "revised" in late.warnings[0]
    conflict = select_annual([fact(), fact(value=105)], as_of=NOW)
    assert conflict.periods[0].revenue is None and "Conflicting" in conflict.warnings[0]
    assert not select_annual([fact(unit="EUR"), fact(taxonomy="other")]).periods
    with pytest.raises(ValueError):
        select_annual([fact(value=float("inf"))])
    with pytest.raises(ValueError):
        select_annual([], as_of=datetime(2026, 1, 1))


def test_incompatible_periods_and_negative_cash_purchases():
    annual = select_annual(
        [
            fact(),
            fact("GrossProfit", 45, period_start="2025-01-05"),
            fact("NetCashProvidedByUsedInOperatingActivities", 30),
            fact("PaymentsToAcquirePropertyPlantAndEquipment", -5),
            fact(period_start="2023-01-01", period_end="2023-12-31"),
        ]
    )
    assert len(annual.periods) == 1
    assert annual.periods[0].gross_profit is None
    assert annual.periods[0].free_cash_flow is not None
    assert annual.periods[0].free_cash_flow.value == 25
    assert len(annual.warnings) == 2


def test_claim_scope_time_and_period():
    source = MetricObservation(
        id=uuid4(),
        run_id=uuid4(),
        instrument_id=uuid4(),
        metric_name="margin",
        evidence_id=uuid4(),
        value=0.2,
        unit="percent",
        observed_at=NOW,
        provider="fixture",
        period="2025",
    )
    claim = VerifiableClaim(
        statement="Observed margin",
        evidence_ids=[source.evidence_id],
        observed_at=NOW,
        numeric_claims=[
            NumericClaim(
                metric_name="margin",
                value=0.2,
                unit="percent",
                evidence_id=source.evidence_id,
                period="2025",
            )
        ],
    )
    other = source.model_copy(update=dict(evidence_id=uuid4(), value=0.4))
    verify = ClaimContradictionVerifier().verify
    assert verify([claim], [source, other], as_of=NOW).blocked
    for change in [
        dict(period="2024"),
        dict(instrument_id=uuid4()),
        dict(run_id=uuid4()),
        dict(unit="USD"),
    ]:
        assert verify([claim], [source, other.model_copy(update=change)], as_of=NOW).approved
    assert verify(
        [claim], [source.model_copy(update=dict(observed_at=NOW + timedelta(seconds=1)))], as_of=NOW
    ).blocked
    assert verify(
        [claim.model_copy(update=dict(observed_at=NOW + timedelta(seconds=1)))], [source], as_of=NOW
    ).blocked
    assert verify(
        [claim.model_copy(update=dict(evidence_ids=[other.evidence_id]))],
        [source, other.model_copy(update=dict(period="2024"))],
        as_of=NOW,
    ).blocked


def test_stable_brief_and_exact_inputs(tmp_path):
    app = create_app(tmp_path / "x.db")
    client = TestClient(app)
    briefs = []
    for _ in range(3):
        run = client.post("/api/v1/research-runs", json={"ticker": "AAPL"}).json()["id"]
        assert process_one(app.state.runner, handler).status == "completed"
        report = client.get(f"/api/v1/research-runs/{run}/reports/latest").json()
        briefs.append(report["decision_brief"])
        fundamentals = next(s for s in report["sections"] if s["title"] == "fundamentals")
        claims = {
            c["metric_name"]: c for f in fundamentals["findings"] for c in f["numeric_claims"]
        }
        growth = claims["revenue_growth"]
        assert growth["value"] == 0.25
        assert [i["accession_number"] for i in growth["inputs"]] == [
            "sample-AAPL-2024",
            "sample-AAPL-2023",
        ]
        assert growth["evidence_id"] in report["evidence_links"]
    assert briefs[0] == briefs[1] == briefs[2]


@pytest.mark.parametrize(
    "change", ["unit", "value", "display", "evidence_id", "url", "raw", "technical"]
)
def test_changed_snapshots_and_artifacts_cannot_publish(tmp_path, change):
    app = create_app(tmp_path / "x.db")
    client = TestClient(app)
    job = client.post("/api/v1/research-jobs", json={"ticker": "AAPL"}).json()
    repo = app.state.repository
    run = UUID(job["run_id"])
    pipeline = handler(repo, run)

    def step(name):
        if name == "report":
            lane = {"url": "statements", "raw": "statements", "technical": "technical"}.get(
                change, "fundamentals"
            )
            payload = json.loads(
                next(r["payload_json"] for r in repo.snapshots(run) if r["lane"] == lane)
            )
            if change == "raw":
                with repo.database.connect() as db:
                    artifact = db.execute(
                        "SELECT raw_artifact_id FROM evidence WHERE id=?", (payload["evidence_id"],)
                    ).fetchone()[0]
                pipeline.artifacts._path_for(artifact, ".txt").write_text("{}")
            elif change == "technical":
                payload["trend"] = "invented"
            elif change in ("url", "evidence_id"):
                payload[change] = "https://example.test/wrong" if change == "url" else str(uuid4())
            else:
                payload["metrics"]["gross_margin"][change] = 999 if change == "value" else "wrong"
            repo.upsert_snapshot(run, lane, "completed", payload)
        pipeline(name)

    assert app.state.runner.run(UUID(job["id"]), step).status == "failed"
    assert repo.latest_report(run) is None


def test_market_data_rejects_future_dates_invalid_prices_and_foreign_symbols():
    from financial_ai.providers.synthetic import SyntheticCollector
    from financial_ai.workflow.verification import check_timestamps_and_prices

    collector = SyntheticCollector()
    run = {"symbol": "AAPL"}
    for key, value in (
        ("symbol", "MSFT"),
        ("price", float("nan")),
        ("price", True),
        ("as_of", "2099-01-01T00:00:00Z"),
    ):
        source = collector.collect("quote", run)
        source.payload[key] = value
        with pytest.raises(ValueError):
            check_timestamps_and_prices("quote", source, run)
    source = collector.collect("ohlcv", run)
    source.payload["candles"].reverse()
    with pytest.raises(ValueError):
        check_timestamps_and_prices("ohlcv", source, run)


def test_sec_facts_reach_verified_report_through_live_adapter(tmp_path):
    from financial_ai.providers.synthetic import SyntheticCollector
    from financial_ai.providers.live import LiveCollector
    from financial_ai.data.http import SharedHttpClient, HttpResponse
    from financial_ai.workflow.pipeline import ResearchPipeline
    from settings import Settings

    def transport(request, *_):
        if request.url.endswith("company_tickers.json"):
            body = {"0": dict(ticker="AAPL", cik_str=320193, title="Fixture")}
        elif "submissions/" in request.url:
            body = {
                "filings": {
                    "recent": {
                        "accessionNumber": ["0000320193-24-000001"],
                        "form": ["10-K"],
                        "primaryDocument": ["fixture.htm"],
                        "filingDate": ["2024-02-01"],
                        "acceptanceDateTime": ["2024-02-01T10:00:00-05:00"],
                    }
                }
            }
        else:
            body = {
                "facts": {
                    "us-gaap": {
                        tag: {
                            "units": {
                                "USD": [
                                    dict(
                                        start="2023-01-01",
                                        end="2023-12-31",
                                        accn="0000320193-24-000001",
                                        filed="2024-02-01",
                                        form="10-K",
                                        val=v,
                                    )
                                ]
                            }
                        }
                        for tag, v in (
                            ("Revenues", 100),
                            ("GrossProfit", 35),
                            ("NetCashProvidedByUsedInOperatingActivities", 20),
                            ("PaymentsToAcquirePropertyPlantAndEquipment", 4),
                        )
                    }
                }
            }
        return HttpResponse(200, {}, json.dumps(body).encode())

    live = LiveCollector(Settings(_env_file=None), http=SharedHttpClient(transport))

    class OfflineCollector(SyntheticCollector):
        def collect(self, lane, run):
            if lane in {"statements", "filings"}:
                return live.collect(lane, run)
            return super().collect(lane, run)

    app = create_app(tmp_path / "x.db")
    client = TestClient(app)
    run = client.post("/api/v1/research-runs", json={"ticker": "AAPL"}).json()["id"]
    job = process_one(
        app.state.runner,
        lambda repo, ident: ResearchPipeline(repo, ident, OfflineCollector(), runtime=tmp_path),
    )
    assert job.status == "completed"
    report = client.get(f"/api/v1/research-runs/{run}/reports/latest").json()
    sections = {s["title"]: s["findings"] for s in report["sections"]}
    claims = {c["metric_name"]: c for f in sections["fundamentals"] for c in f["numeric_claims"]}
    assert claims["gross_margin"]["value"] == 0.35
    assert claims["free_cash_flow"]["value"] == 16
    assert claims["free_cash_flow"]["inputs"][0]["accepted_at"] == "2024-02-01T15:00:00Z"
    assert report["evidence_links"][claims["gross_margin"]["evidence_id"]].endswith(
        "/CIK0000320193.json"
    )
