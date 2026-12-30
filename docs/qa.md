# Research Q&A

POST `/api/v1/research-runs/{run_id}/qa` with `{"question":"Revenue risks?"}`.
GET the same URL for the last 100 persisted turns for that run. Migration 7 adds
history. The UI displays history and suggested questions, validated streamed
excerpts, citation previews, and exact document URLs (including original fragments).

The worker indexes completed research evidence in a separate SQLite file.
Use **Find passages without a model** in Research chat to inspect local matches
even if generation is disabled. This action never invokes the chat provider.
**Ask question** continues to require a configured provider and validated quotes.
The evidence filters apply to both actions. For example, a POST body can be

```json
{
  "question": "Revenue",
  "period_end": "2024-12-31",
  "as_of": "2025-12-31T21:00:00Z",
  "kind": "statement",
  "hybrid": true,
  "passages_only": true
}
```

Only the question is required. The UTC availability control corresponds to a
timezone-aware timestamp at or before now. Publication and collection must
both be at or before that instant. A period end instead selects the exact
reported date. A historical cutoff before collection produces no matches even
when a filing covers an earlier period. The system does not infer either
filter from question text. Select a source type to limit results to statements,
filings, quotes, instrument profiles, articles, reports or releases.

Keyword search includes a term coverage reranker. Hybrid adds a local CPU
vector search for small scopes. Check saved warnings for fallback. The
`passages` status contains search hits in the existing claim event format.
Review them in the original source before using them. Each saved turn includes
the applied cutoff, requested filters and source metadata. Statement passages
are projections of collected fields, so an excerpt can differ from the native
presentation of the filing. See [retrieval](retrieval.md).

Decomposition is bounded to three subqueries and eight context chunks. Each answer
is a selection of exact excerpts, not unrestricted synthesis. Citation IDs and
quotes must match retrieved context; URLs are supplied by the server and rechecked
against relational evidence. Malformed answers return safe JSON 422 before any SSE
content or history write. Provider errors return 503. Validated claims are streamed
as `claim` events followed by `complete`. This intentionally buffers model generation
before streaming. A disconnected client can reload persisted history.

History is displayed but never treated as factual context for later questions.
Follow-ups should name their subject. Exact-quote checks establish provenance, not
semantic relevance or truth of a source. Retrieved documents remain untrusted.
No new keys or dependencies are required. Offline tests inject a fixture model.

## Prompt limits and usage

Q&A sends the ticker once and gives each source record a label local to that
question. The model still sees the full selected passages in rank order,
their chunk IDs, kind, section, period and publication/retrieval times.
The server retains the original evidence IDs, hashes and citation URLs.
The application checks returned
quotes and IDs independently of the model.

`QA_MAX_PROMPT_BYTES` defaults to 12,288 (range 1,024–65,536). It limits the
combined UTF-8 content of the system and user messages. Provider templates,
schema and output are additional. Allow room for those and up to 1,500
generated tokens in the model context window. If a prompt exceeds the limit,
the API returns `context_limit` before model dispatch or model quota use.
Narrow the period or source, or choose passage search. No passage is cut to fit.

Open **Model usage** on a saved model turn for the configured provider/model,
passage count, prompt bytes and provider-reported token counts. Unavailable
counts appear as **unreported**. History omits rejected and failed generations,
which may still consume tokens. These figures cannot serve as a billing ledger.
See [the development experiments](research-experiments.md) for the small
local model's high rejection rate.
