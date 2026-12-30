from datetime import UTC, datetime
from uuid import uuid4

import pytest

from financial_ai.domain.models import AssetType, Evidence, EvidenceKind, Instrument, ResearchRun
from financial_ai.storage import Database, ResearchRepository
from financial_ai.retrieval.index import ResearchIndex, SourceText, chunks


NOW = datetime(2026, 9, 4, tzinfo=UTC)


def test_real_chroma_persists_and_filters_without_model_download(tmp_path):
    pytest.importorskip("chromadb")
    from financial_ai.retrieval.vector import ChromaIndex

    class FixtureEmbeddings:
        def encode(self, texts):
            return [[1.0, 0.0, 0.5] for _ in texts]

    db = Database(tmp_path / "source.db")
    db.migrate_to_latest()
    first, other = source(db, "AAPL"), source(db, "MSFT")
    vector = ChromaIndex(tmp_path / "chroma", FixtureEmbeddings(), model_version="fixture-v1")
    vector.upsert(chunks(first) + chunks(other))
    vector.upsert(chunks(first))
    reopened = ChromaIndex(tmp_path / "chroma", FixtureEmbeddings(), model_version="fixture-v1")
    assert reopened.collection.count() == 4
    ids = reopened.search("Revenue", {"ticker": "AAPL", "run_id": str(first.run_id)}, 10)
    assert set(ids) == {r["id"] for r in chunks(first)}


def source(db, ticker):
    repo = ResearchRepository(db)
    instrument = Instrument(id=uuid4(), symbol=ticker, currency="USD", asset_type=AssetType.EQUITY)
    with db.connect() as connection:
        exists = connection.execute(
            "SELECT id FROM instruments WHERE symbol=?", (ticker,)
        ).fetchone()
    if exists is None:
        repo.add_instrument(instrument)
    # Reuse existing instrument when exercising two runs of the same ticker.
    with db.connect() as connection:
        row = connection.execute("SELECT id FROM instruments WHERE symbol=?", (ticker,)).fetchone()
    from uuid import UUID

    run = ResearchRun(
        id=uuid4(), instrument_id=UUID(row["id"]), requested_at=NOW, provider_config_version="test"
    )
    repo.add_run(run)
    evidence = Evidence(
        id=uuid4(),
        run_id=run.id,
        provider="sec",
        kind=EvidenceKind.FILING,
        retrieved_at=NOW,
        locator=str(uuid4()),
        content_hash="fixture",
        exact_url="https://example.com/filing",
    )
    repo.add_evidence(evidence)
    return SourceText(
        ticker=ticker,
        run_id=run.id,
        evidence_id=evidence.id,
        source_url=evidence.exact_url,
        kind="filing",
        period="2026",
        published_at=NOW,
        retrieved_at=NOW,
        text="# Risks\nRevenue faces pressure.\n\n# Results\nMargins improved.",
    )


class BrokenVector:
    def upsert(self, records):
        raise RuntimeError("embedding failed")

    def search(self, query, filters, limit):
        raise RuntimeError("search failed")


def test_failure_restart_dedup_and_source_integrity(tmp_path):
    db = Database(tmp_path / "sources.db")
    db.migrate_to_latest()
    document = source(db, "AAPL")
    index = ResearchIndex(db, tmp_path / "fts.db", BrokenVector())
    assert index.index(document)
    index.index(document)
    restarted = ResearchIndex(db, tmp_path / "fts.db", BrokenVector())
    hits, warnings = restarted.search("Revenue", ticker="AAPL", run_id=document.run_id, as_of=NOW)
    assert len(hits) == 1 and warnings
    assert hits[0]["section"] == "Risks"
    assert ResearchRepository(db).count("evidence") == 1


def test_fusion_includes_semantic_only_match_and_honors_as_of(tmp_path):
    db = Database(tmp_path / "sources.db")
    db.migrate_to_latest()
    document = source(db, "AAPL")
    records = chunks(document)

    class SemanticFixture:
        def upsert(self, records):
            pass

        def search(self, query, filters, limit):
            return [records[1]["id"], records[0]["id"]]

    index = ResearchIndex(db, tmp_path / "fts.db", SemanticFixture())
    index.index(document)
    hits, _ = index.search("Revenue", ticker="AAPL", run_id=document.run_id, as_of=NOW)
    assert [r["id"] for r in hits] == [records[0]["id"], records[1]["id"]]
    from datetime import timedelta

    assert (
        index.search(
            "Revenue", ticker="AAPL", run_id=document.run_id, as_of=NOW - timedelta(days=1)
        )[0]
        == []
    )


def test_cross_ticker_and_run_results_are_discarded(tmp_path):
    db = Database(tmp_path / "sources.db")
    db.migrate_to_latest()
    first, other = source(db, "AAPL"), source(db, "MSFT")
    index = ResearchIndex(db, tmp_path / "fts.db")
    index.index(first)
    index.index(other)
    another_run = source(db, "AAPL")
    index.index(another_run)

    class LeakyVector:
        def upsert(self, records):
            pass

        def search(self, query, filters, limit):
            return [r["id"] for r in chunks(other)]

    index.vector = LeakyVector()
    hits, _ = index.search("Revenue", ticker="AAPL", run_id=first.run_id, as_of=NOW)
    assert len(hits) == 1 and hits[0]["run_id"] == str(first.run_id)
    assert index.search("Revenue", ticker="AAPL", run_id=other.run_id, as_of=NOW)[0] == []
    assert (
        index.search("Revenue", ticker="AAPL", run_id=first.run_id, as_of=NOW, period="2025")[0]
        == []
    )


@pytest.mark.parametrize(
    "text", ["data:image/png;base64,abc", "api_key=secret", "<svg>chart</svg>", "A" * 200]
)
def test_excluded_payloads_never_enter_indexes(tmp_path, text):
    db = Database(tmp_path / "sources.db")
    db.migrate_to_latest()
    document = source(db, "AAPL").model_copy(update={"text": text})
    index = ResearchIndex(db, tmp_path / "fts.db")
    with pytest.raises(ValueError, match="excluded"):
        index.index(document)
    assert index.search("Revenue", ticker="AAPL", run_id=document.run_id, as_of=NOW)[0] == []


def test_existing_index_backfill_replay_and_exact_cutoff(tmp_path):
    import sqlite3
    import json
    from datetime import timedelta, timezone
    from contextlib import closing

    db = Database(tmp_path / "source.db")
    db.migrate_to_latest()
    stamp = (NOW + timedelta(microseconds=1)).astimezone(timezone(timedelta(hours=-7)))
    original = source(db, "AAPL").model_copy(update={"published_at": stamp})
    path = tmp_path / "legacy.db"
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("CREATE TABLE chunks(id TEXT PRIMARY KEY, metadata TEXT NOT NULL)")
        conn.execute("CREATE VIRTUAL TABLE chunks_fts USING fts5(id UNINDEXED,text)")
        for row in chunks(original):
            conn.execute("INSERT INTO chunks VALUES(?,?)", (row["id"], json.dumps(row)))
            conn.execute("INSERT INTO chunks_fts VALUES(?,?)", (row["id"], row["text"]))
    index = ResearchIndex(db, path)

    def find(at):
        return index.search("Revenue", ticker="AAPL", run_id=original.run_id, as_of=at)[0]

    assert not find(NOW)
    assert find(stamp) == chunks(original)[:1]
    index.index_many([original, original])
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("SELECT count(*) FROM chunk_scope").fetchone()[0] == 2
    with pytest.raises(ValueError, match="mix evidence"):
        index.index_many([original, source(db, "MSFT")])


def test_hybrid_scope_limits_and_vocabulary_fallback(tmp_path):
    db = Database(tmp_path / "source.db")
    db.migrate_to_latest()
    doc = source(db, "AAPL")
    index = ResearchIndex(db, tmp_path / "fts.db")

    def search():
        return index.search("Revenue", ticker="AAPL", run_id=doc.run_id, as_of=NOW, hybrid=True)

    index.index(doc.model_copy(update={"text": "Revenue\n\nThe"}))
    hits, notes = search()
    assert hits[0]["text"] == "Revenue" and "vocabulary" in notes[0]
    index.index(doc.model_copy(update={"text": "\n\n".join(f"Revenue {i}" for i in range(511))}))
    hits, notes = search()
    assert len(hits) == 10 and "512" in notes[0]


def test_interleaved_rows_filtered_before_candidate_limit(tmp_path):
    from datetime import timedelta

    db = Database(tmp_path / "source.db")
    db.migrate_to_latest()
    target = source(db, "AAPL")
    other = source(db, "AAPL")
    index = ResearchIndex(db, tmp_path / "fts.db")
    index.index(target.model_copy(update={"text": "Opening paragraph."}))
    noise = "\n\n".join(f"Revenue revenue revenue {i}" for i in range(12))
    index.index(other.model_copy(update={"text": noise}))
    index.index_many(
        [
            target.model_copy(update={"text": noise, "kind": "article"}),
            target.model_copy(update={"text": "old " + noise, "period": "2025"}),
            target.model_copy(
                update={"text": "future " + noise, "retrieved_at": NOW + timedelta(seconds=1)}
            ),
        ]
    )
    index.index(target)
    for hybrid in (False, True):
        hits, warnings = index.search(
            "Revenue",
            run_id=target.run_id,
            ticker="AAPL",
            kind="filing",
            period="2026",
            as_of=NOW,
            limit=1,
            hybrid=hybrid,
        )
        assert not warnings
        assert hits == chunks(target)[:1]
