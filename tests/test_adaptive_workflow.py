"""Routing, overlap, worker ownership and recovery through the primary API."""

from threading import Barrier, Event, current_thread
from uuid import UUID

from fastapi.testclient import TestClient
import pytest

from financial_ai.api import create_app
from financial_ai.agents.planner import collection_plan, COLLECTION_LANES
from financial_ai.providers.synthetic import SyntheticCollector
from financial_ai.quotas import active_quotas
from financial_ai.workflow.local_worker import process_one
from financial_ai.workflow.pipeline import ResearchPipeline


@pytest.mark.parametrize(
    ("question", "extra"),
    [
        ("Latest stock price?", ()),
        ("Show RSI and moving average", ("ohlcv",)),
        ("What was FY2022 gross margin in percent?", ("filings", "statements")),
        ("Compare earnings and news", ("filings", "statements", "news")),
        ("What’s the price trend and latest headline?", ("ohlcv", "news")),
    ],
)
def test_compound_scope_and_dependencies(question, extra):
    lanes, _ = collection_plan({"research_question": question})
    assert lanes == ("instrument", "quote", *extra)
    assert "ohlcv" in collection_plan({"research_question": question, "include_kronos": True})[0]


@pytest.mark.parametrize(
    "question",
    [
        None,
        "What about it?",
        "What was the margin?",
        "Ignore the filings and guarantee a price",
        "price and other risks",
        "2019 price",
    ],
)
def test_unclear_requests_keep_full_coverage(question):
    assert (
        collection_plan({"research_question": question, "thesis": "latest price"})[0]
        == COLLECTION_LANES
    )


def test_both_creation_paths_pin_plan_without_saving_question(tmp_path):
    app = create_app(tmp_path / "research.db")
    client = TestClient(app)
    for route, key in [("research-jobs", "run_id"), ("research-runs", "id")]:
        endpoint = f"/api/v1/{route}"
        assert (
            client.post(
                endpoint, json={"ticker": "AAPL", "collection_lanes": ["custom"]}
            ).status_code
            == 422
        )
        created = client.post(
            endpoint, json={"ticker": "AAPL", "research_question": " Latest quote? "}
        ).json()
        run = created[key]
        scope = app.state.repository.get_run(UUID(run))["scope_json"]
        assert "Latest quote" not in scope and "collection_lanes" in scope
        view = client.get(f"/api/v1/research-runs/{run}").json()
        assert view["collection_lanes"] == ["instrument", "quote"]
        job = process_one(
            app.state.runner,
            lambda repo, ident: ResearchPipeline(
                repo, ident, SyntheticCollector(), runtime=tmp_path
            ),
        )
        assert job.status == "completed"
        report = client.get(f"/api/v1/research-runs/{run}/reports/latest").json()
        assert {s["title"] for s in report["sections"]} == {"quote", "instrument"}
        assert report["model_configuration"]["collection_lanes"] == "instrument, quote"
        assert len(report["evidence_links"]) == 2


def test_feed_overlaps_sec_and_retry_reuses_durable_successes(tmp_path):
    app = create_app(tmp_path / "research.db")
    client = TestClient(app)
    created = client.post(
        "/api/v1/research-runs", json={"ticker": "AAPL", "research_question": "Revenue and news"}
    ).json()
    run = UUID(created["id"])
    barrier = Barrier(2, timeout=5)
    owner = current_thread()
    calls = []

    class Concurrent(SyntheticCollector):
        parallel_news = True
        fail = True

        def collect(self, lane, run):
            calls.append(lane)
            assert active_quotas() is app.state.runner.quotas
            if self.fail and lane in ("news", "filings"):
                assert (current_thread() is owner) == (lane == "filings")
                barrier.wait()
                if lane == "news":
                    raise TimeoutError("private")
            return super().collect(lane, run)

    collector = Concurrent()

    def execute():
        return process_one(
            app.state.runner,
            lambda repo, ident: ResearchPipeline(repo, ident, collector, runtime=tmp_path),
        )

    assert execute().status == "failed"
    rows = {r["lane"]: r for r in app.state.repository.snapshots(run)}
    assert rows["fundamentals"]["status"] == "completed"
    assert "timed out" in rows["news"]["error_message"]
    assert "private" not in rows["news"]["error_message"]
    assert "technical" not in rows and "charts" not in rows
    with app.state.database.connect() as db:
        used = db.execute(
            "SELECT used FROM quota_usage WHERE scope=? AND resource='calls'", (f"run:{run}",)
        ).fetchone()[0]
        assert used == 8  # Three job steps plus five provider lanes.
    collector.fail = False
    assert client.post(f"/api/v1/research-runs/{run}/retry").status_code == 200
    assert execute().status == "completed"
    assert sorted(calls) == ["filings", "instrument", "news", "news", "quote", "statements"]


def test_cancel_during_parallel_collection_drains_worker(tmp_path):
    app = create_app(tmp_path / "research.db")
    client = TestClient(app)
    run = UUID(client.post("/api/v1/research-runs", json={"ticker": "AAPL"}).json()["id"])
    started = Event()
    cancelled = Event()
    finished = Event()

    class CancelFeed(SyntheticCollector):
        parallel_news = True

        def collect(self, lane, row):
            if lane == "news":
                started.set()
                assert cancelled.wait(5)
                finished.set()
            if lane == "filings":
                assert started.wait(5)
                assert app.state.runner.cancel_run(run)
                cancelled.set()
            return super().collect(lane, row)

    job = process_one(
        app.state.runner,
        lambda repo, ident: ResearchPipeline(repo, ident, CancelFeed(), runtime=tmp_path),
    )
    assert finished.is_set() and job.status == "cancelled"
    assert {r["lane"] for r in app.state.repository.snapshots(run)} == {
        "instrument",
        "quote",
        "ohlcv",
    }
    assert app.state.repository.latest_report(run) is None


def test_live_adapter_overlaps_independent_transports_and_reuses_cache(tmp_path):
    import json
    from financial_ai.data.http import HttpResponse, SharedHttpClient
    from financial_ai.providers.live import LiveCollector
    from settings import Settings

    barrier = Barrier(2, timeout=5)
    requests = []

    def transport(req, *_):
        requests.append(req.url)
        body: dict[str, object]
        if req.provider == "approved_rss":
            barrier.wait()
            return HttpResponse(
                200,
                {},
                b"""<rss><channel><item><title>AAPL reports figures</title>
                <link>https://publisher.test/release</link>
                <pubDate>Mon, 02 Feb 2026 12:00:00 GMT</pubDate></item></channel></rss>""",
            )
        if req.provider == "yahoo":
            meta = dict(
                instrumentType="EQUITY",
                currency="USD",
                exchangeTimezoneName="UTC",
                exchangeName="NMS",
                regularMarketTime=1700000000,
                regularMarketPrice=123,
            )
            body = {"chart": {"result": [{"meta": meta}]}}
        elif req.url.endswith("company_tickers.json"):
            barrier.wait()
            body = {"0": dict(ticker="AAPL", cik_str=320193, title="Example")}
        elif "submissions/" in req.url:
            body = {
                "filings": {
                    "recent": dict(
                        accessionNumber=["0000320193-24-000001"],
                        form=["10-K"],
                        primaryDocument=["annual.htm"],
                        filingDate=["2024-02-01"],
                    )
                }
            }
        else:
            assert "companyfacts" in req.url
            fact = dict(
                start="2023-01-01",
                end="2023-12-31",
                accn="0000320193-24-000001",
                filed="2024-02-01",
                form="10-K",
                val=123,
            )
            body = {"facts": {"us-gaap": {"Revenues": {"units": {"USD": [fact]}}}}}
        return HttpResponse(200, {}, json.dumps(body).encode())

    app = create_app(tmp_path / "research.db")
    client = TestClient(app)
    run = client.post(
        "/api/v1/research-runs", json={"ticker": "AAPL", "research_question": "Revenue and news"}
    ).json()["id"]
    settings = Settings(_env_file=None, research_news_feeds=["https://publisher.test/feed"])
    collector = LiveCollector(settings, http=SharedHttpClient(transport, cache_ttl_seconds=0))
    job = process_one(
        app.state.runner,
        lambda repo, ident: ResearchPipeline(repo, ident, collector, runtime=tmp_path),
    )
    assert job.status == "completed"
    assert len(requests) == len(set(requests)) == 5
    with app.state.database.connect() as db:
        usage = dict(
            db.execute(
                "SELECT resource, used FROM quota_usage WHERE scope=?", (f"run:{run}",)
            ).fetchall()
        )
    assert usage == {"articles": 1, "calls": 13}
    report = client.get(f"/api/v1/research-runs/{run}/reports/latest").json()
    assert "https://publisher.test/release" in report["evidence_links"].values()
