import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from financial_ai.api import create_app
from financial_ai.domain.models import Evidence, EvidenceKind
from financial_ai.llm.contracts import ChatResponse
from financial_ai.retrieval.index import SourceText, chunks


def setup(tmp_path):
    app = create_app(tmp_path / "qa.db")
    client = TestClient(app)
    run = UUID(client.post("/api/v1/research-runs", json={"ticker": "AAPL"}).json()["id"])
    now = datetime(2026, 1, 1, tzinfo=UTC)
    evidence = Evidence(
        id=uuid4(),
        run_id=run,
        provider="sec",
        kind=EvidenceKind.FILING,
        retrieved_at=now,
        locator="filing",
        content_hash="test",
        exact_url="https://example.com/filing#risks",
    )
    app.state.repository.add_evidence(evidence)
    source = SourceText(
        ticker="AAPL",
        run_id=run,
        evidence_id=evidence.id,
        source_url=evidence.exact_url,
        kind="filing",
        period="2026",
        published_at=now,
        retrieved_at=now,
        text="# Risks\nRevenue faces pressure.",
    )
    app.state.qa.index.index(source)
    return app, client, run, chunks(source)[0]


class Model:
    def __init__(self, content):
        self.content = content

    async def complete(self, messages, token_budget):
        return ChatResponse(content=json.dumps(self.content), provider="fixture", model="fixture")


def test_answer_stream_and_persistent_history(tmp_path):
    app, client, run, chunk = setup(tmp_path)
    app.state.qa.provider = Model(
        {"spans": [{"chunk_id": chunk["id"], "quote": "Revenue faces pressure."}]}
    )
    response = client.post(f"/api/v1/research-runs/{run}/qa", json={"question": "Revenue risks?"})
    assert response.status_code == 200 and "event: claim" in response.text
    assert "https://example.com/filing#risks" in response.text
    restarted = TestClient(create_app(tmp_path / "qa.db"))
    assert len(restarted.get(f"/api/v1/research-runs/{run}/qa").json()) == 1


def test_invalid_model_citations_never_stream_or_persist(tmp_path):
    app, client, run, chunk = setup(tmp_path)
    for payload in (
        {"answer": "Invented uncited answer"},
        {"spans": [{"quote": "No citation"}]},
        {"spans": [{"chunk_id": "wrong-run", "quote": "Revenue faces pressure."}]},
        {"spans": [{"chunk_id": chunk["id"], "quote": "Revenue guaranteed to double."}]},
    ):
        app.state.qa.provider = Model(payload)
        response = client.post(f"/api/v1/research-runs/{run}/qa", json={"question": "Revenue?"})
        assert response.status_code == 422
        assert "event: claim" not in response.text
    assert client.get(f"/api/v1/research-runs/{run}/qa").json() == []


def test_empty_context_refuses_and_other_run_has_no_history(tmp_path):
    app, client, run, _ = setup(tmp_path)
    response = client.post(f"/api/v1/research-runs/{run}/qa", json={"question": "unfindabletopic"})
    assert "insufficient_evidence" in response.text
    other = client.post("/api/v1/research-runs", json={"ticker": "MSFT"}).json()["id"]
    assert client.get(f"/api/v1/research-runs/{other}/qa").json() == []


def test_find_passages_has_no_chat_call_and_validates_cutoff(tmp_path):
    app, client, run, chunk = setup(tmp_path)
    app.state.qa.provider = object()  # Any attempt to invoke a provider would fail.
    endpoint = f"/api/v1/research-runs/{run}/qa"
    query = dict(question="Revenue", passages_only=True, hybrid=True, kind="filing")
    for invalid in ["2025-01-01T00:00:00", "2099-12-31T00:00:00Z"]:
        assert client.post(endpoint, json=dict(query, as_of=invalid)).status_code == 422
    for extra in [
        {"as_of": "2025-12-31T23:59:59Z"},
        {"kind": "statement"},
        {"period_end": "2025-12-31"},
    ]:
        response = client.post(endpoint, json=query | extra)
        assert "insufficient_evidence" in response.text and "event: claim" not in response.text
    response = client.post(endpoint, json=dict(query, as_of="2026-01-01T00:00:00Z"))
    assert "event: claim" in response.text
    answer = client.get(endpoint).json()[-1]["answer"]
    assert answer["status"] == "passages" and answer["filters"]["hybrid"]
    assert answer["claims"][0]["citation"]["chunk_id"] == chunk["id"]


def test_statement_projection_and_search_through_worker(tmp_path):
    from financial_ai.providers.synthetic import SyntheticCollector
    from financial_ai.workflow.local_worker import process_one
    from financial_ai.workflow.pipeline import ResearchPipeline

    class TruncatedExcerpt(SyntheticCollector):
        def collect(self, lane, run):
            record = super().collect(lane, run)
            if lane == "statements":
                record.text = "Only the first ten facts were summarized."
                facts = record.payload["facts"]
                facts.append(dict(facts[-1], value="123456", accession_number="revision-1"))
                facts.append(dict(facts[-1], value="789012", accepted_at="2099-01-01T00:00:00Z"))
            return record

    app = create_app(tmp_path / "research.db")
    client = TestClient(app)
    run = client.post("/api/v1/research-runs", json={"ticker": "AAPL"}).json()["id"]
    job = process_one(
        app.state.runner,
        lambda repo, ident: ResearchPipeline(repo, ident, TruncatedExcerpt(), runtime=tmp_path),
    )
    assert job.status == "completed"
    path = f"/api/v1/research-runs/{run}/qa"
    query = dict(
        question="ShareBasedCompensation",
        passages_only=True,
        kind="statement",
        period_end="2024-12-31",
    )
    response = client.post(path, json=query)
    assert response.status_code == 200
    claims = client.get(path).json()[-1]["answer"]["claims"]
    assert len(claims) == 2
    assert all(
        c["citation"]["period"] == "2024-12-31" and "Synthetic sample" in c["text"] for c in claims
    )
    assert any("revision-1" in c["text"] and "123456 USD" in c["text"] for c in claims)
    assert any("sample-AAPL-2024" in c["text"] for c in claims)
    assert "789012" not in response.text
    early = client.post(path, json=dict(query, as_of="2025-03-01T00:00:00Z"))
    assert "insufficient_evidence" in early.text
    app.state.repository.upsert_snapshot(
        run, "statements", "completed", {"evidence_id": str(uuid4())}
    )
    assert "insufficient_evidence" in client.post(path, json=query).text


def test_prompt_compaction_preserves_provenance_and_records_measured_usage(tmp_path):
    from types import SimpleNamespace
    from financial_ai.llm.providers import OllamaChatProvider

    app, client, run, chunk = setup(tmp_path)

    class Client:
        async def ainvoke(self, messages, **options):
            assert options["options"] == {"num_predict": 1500, "temperature": 0}
            body = json.loads(messages[-1][1])
            row = body["context"][0]
            assert row["id"] == chunk["id"] and body["ticker"] == "AAPL"
            for field in ("period", "section", "kind", "published_at", "retrieved_at", "text"):
                assert row[field] == chunk[field]
            assert (
                not {"run_id", "source_hash", "content_hash", "evidence_id", "source_url"}
                & row.keys()
            )
            return SimpleNamespace(
                content=json.dumps({"spans": [{"chunk_id": row["id"], "quote": row["text"]}]}),
                usage_metadata={"input_tokens": 201, "output_tokens": 45, "other": "private"},
            )

    app.state.qa.provider = OllamaChatProvider("local-test", "http://localhost", Client())
    path = f"/api/v1/research-runs/{run}/qa"
    response = client.post(path, json={"question": "Revenue?"})
    assert response.status_code == 200
    answer = client.get(path).json()[-1]["answer"]
    assert answer["inference"]["input_tokens"] == 201 and answer["inference"]["output_tokens"] == 45
    assert answer["inference"]["passages"] == 1 and "private" not in response.text
    citation = answer["claims"][0]["citation"]
    assert (
        citation["evidence_id"] == chunk["evidence_id"] and citation["url"] == chunk["source_url"]
    )


def test_prompt_budget_counts_utf8_without_truncation_or_charging(tmp_path):
    from financial_ai.retrieval.context import prepare_prompt

    app, client, run, chunk = setup(tmp_path)
    question = "Revenue " + "€" * 500
    messages = prepare_prompt(question, [chunk])
    size = sum(len(m.content.encode()) for m in messages)
    assert size > sum(len(m.content) for m in messages)
    app.state.qa.max_prompt_bytes = size - 1
    app.state.qa.provider = Model({"spans": []})
    path = f"/api/v1/research-runs/{run}/qa"
    response = client.post(path, json={"question": question})
    assert "context_limit" in response.text and "event: claim" not in response.text
    with app.state.database.connect() as db:
        assert (
            db.execute(
                "SELECT used FROM quota_usage WHERE scope=? AND resource='models'", (f"run:{run}",)
            ).fetchone()
            is None
        )
    assert (
        "event: claim" in client.post(path, json={"question": question, "passages_only": True}).text
    )
    app.state.qa.max_prompt_bytes = size
    assert client.post(path, json={"question": question}).status_code == 200
    data = client.get(path).json()[-1]["answer"]
    assert data["inference"]["prompt_bytes"] == size
    assert data["inference"]["input_tokens"] is None


def test_source_aliases_preserve_distinct_vintages(tmp_path):
    from financial_ai.retrieval.context import prepare_prompt

    _, _, _, chunk = setup(tmp_path)
    rows = [chunk, dict(chunk, id="next"), dict(chunk, id="revision", evidence_id=str(uuid4()))]
    messages = prepare_prompt("Revenue?", rows)
    assert [item["source"] for item in json.loads(messages[1].content)["context"]] == [
        "S1",
        "S1",
        "S2",
    ]
