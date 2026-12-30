# Local hybrid retrieval

For the optional external vector adapter, install dependencies with `uv sync --locked --extra vector`. No API key
is needed. Supply a downloaded sentence-transformer directory (for example,
all-MiniLM-L6-v2) to `LocalEmbeddings`; loading uses `local_files_only=True` and
disables remote code. Models are never downloaded during tests or API startup.
Review the chosen model's license before redistribution.

`ChromaIndex(path, embeddings, model_version="pinned-model-revision")` persists
vectors in a collection isolated by model version. Pass it to
`ResearchIndex(source_database, index_path, vector)`. Keep both paths under
`data/runtime/`, separate from the source database. Dependencies are optional to
keep ordinary collection and CI independent of model weights.

Index `SourceText` records only after saving relational evidence. Headings (Markdown
and SEC Item headings) and paragraphs form sections, with bounded character splits
for long paragraphs. HTML must first be converted to plain text. Every chunk retains
source type, ticker, run, URL, period, publication/retrieval dates, evidence ID,
source/content hashes and section. Common secrets and chart/binary payloads are
rejected; this heuristic is not a general-purpose secret detector. Only approved
public source text should be supplied, never configuration or raw provider JSON.

SQLite FTS5 and Chroma are disposable derived indexes; neither writes source records.
Embedding failures return a warning and leave lexical search usable. Reindex the
same sources to repair Chroma; deterministic IDs make retries idempotent. Changed
source versions remain distinct. Callers must filter periods when comparing versions.

`search(query, ticker=..., run_id=..., as_of=..., kind=..., period=...)` performs
filtered lexical and semantic searches, reciprocal-rank fusion (k=60), and a bounded
publication-recency boost (default half-life 90 days). Both retrieval and publication
dates must precede as-of. Semantic IDs are rechecked against local metadata. Scores
are ranking signals only. FastAPI and the local worker share this index.
An optional injected vector adapter still takes precedence for library callers.

## Search in the primary application

The worker stores quotes, instrument metadata, filing summaries and news
headlines with separate source types. It indexes normalized statement facts
as individual passages including period, amount, unit, filing date and
accession. The original dataset remains in the raw artifact. Revised
accessions remain separate. The exact URL points to the dataset and the
accession identifies the filing. These are reported figures, with no attempt
to reconcile conflicting vintages. Price arrays stay out of search.

The SQLite scope table maps FTS row IDs to ticker, run, kind, period and the
later of retrieval and publication in UTC. Opening an older derived index
backfills it once in a transaction. Stop older writers before upgrading.
Old entries retain their original labels and dates. Run fresh collection
to obtain new period-specific passages. New batches update all three tables
atomically. Search limits candidates per channel to four times the requested
depth. FTS still uses corpus-wide BM25 statistics. Rank ties use insertion
order, then the fusion step uses stable IDs. The final reranker stably sorts
adjacent passages with identical publication times by distinct nontrivial
query terms matched. The default chat path reranks twelve candidates and
keeps four per subquery, up to eight total.

Selecting hybrid in [Research chat](qa.md) fits TF-IDF and truncated SVD
on 2–512 eligible passages per subquery, with at most 32 components and
seed 1729. It fuses positive cosine matches with BM25. This is local latent
semantic analysis, with no pretrained model or network call. A small or
oversized scope or unusable vocabulary produces a visible fallback warning.
The fit is recomputed on demand to avoid retaining data across runs or
cutoffs. It costs more than keyword search and can surface weak associations.
See [development measurements](research-experiments.md) for the trade-offs.

References: [Chroma query API](https://docs.trychroma.com/docs/querying-collections/query-and-get),
[local embedding API](https://www.sbert.net/docs/package_reference/sentence_transformer/model.html).
