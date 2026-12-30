# Replacement workflow integration status

The replacement now has a shared `ResearchPipeline` worker factory for local and
Redis execution. It does not import `main`, `agents` or Flask. This is a bounded
initial integration, not a claim that all previous research functionality has
achieved parity. Legacy deletion remains gated on the checks below.

## Running the replacement explicitly

Keep LLMs disabled for deterministic reports. In `.env` configure:

```dotenv
ENABLE_LIVE_RESEARCH=true
SEC_USER_AGENT=YourApplication your-actual-contact-email
RESEARCH_NEWS_FEEDS=["https://your-reviewed-publisher/feed.xml"]
DOCUMENT_ALLOWED_HOSTS=["www.sec.gov","data.sec.gov","api.gdeltproject.org","your-reviewed-publisher"]
WORKER_HANDLER_FACTORY=financial_ai.workflow.pipeline:handler
```

Replace the contact and feed placeholders; don't use a fake SEC identity. Feed
hosts must explicitly pass the existing download allowlist. No paid key is
required for this collector. Startup rejects live mode without a contact address.
Run the API/UI as documented in deployment.md, plus a third terminal:

```bash
uv run python -m financial_ai.workflow.local_worker
```

Only one local worker may own a SQLite queue. `--once` processes at most one
pending job; `--recover` requeues interrupted work and must only be used after
the previous owner stopped. For Postgres/Redis, use the existing Redis worker
with this same trusted factory. Compose remains an explicit offline demo by
default; a reviewed environment override is required to enable this factory.
The API job-run endpoint refuses an unconfigured local collector instead of
returning a false successful no-op.

## What is wired and tested offline

- Free Yahoo chart endpoint: identity, quote and adjusted-close history behind
  bounded shared HTTP. This is an explicit direct adapter, not an undocumented
  OpenBB fallback. Availability/usage terms still require live verification.
- SEC filing metadata and normalized company facts; annual USD duration/instant
  mapping avoids quarterly and mixed-currency arithmetic. Missing values remain
  unavailable. Full filing bodies are not yet collected by this factory.
- One configured RSS feed with strict ticker-headline matching. Only source
  headlines are summarized; this does not establish sentiment or materiality.
- Relational evidence, raw filesystem artifacts, citation-linked extractive
  reports, deterministic financial/technical calculations, and a bounded SVG
  history chart (no base64). Chart series are not put into the text index.
- Source-text indexing into the same isolated FTS index used by the API's Q&A.
  Q&A uses the existing citation-enforcing optional Groq/local-model interface;
  fixture model tests verify source links. Live LLM quality is not validated.
- Failed coverage retains usable evidence and a partial report, and marks the
  job/run failed. The dashboard now exposes that partial report. Retry reuses
  successful source lanes. Cancellation is checked between requests and steps.

Run `uv run pytest tests/test_replacement_pipeline.py tests/test_live_collector.py --no-cov`
for fixture collection → durable worker → analysis → report → retrieval/Q&A,
partial failure/retry, and conservative financial mapping checks.

## Remaining retirement gates

Do not delete Flask/legacy storage on the strength of these initial tests alone.
Live SEC/Yahoo/feed validation needs a real configured SEC contact and approved
publisher feed. ETF holdings/fees, broader company-news relevance, full document
collection, synthesis beyond extractive headlines/facts, valuation/analyst coverage
and optional forecast integration still need end-to-end coverage in this factory.
ETF corporate statement lanes are labelled not-applicable, not company data.
No unvalidated BUY/SELL forecast behavior will be preserved as a parity requirement.

After those gates pass, archive old data with the legacy migration utility, remove
the legacy entrypoints/compatibility modules and their dependencies, replace
characterization tests with the verified replacement tests, and enforce a static
import boundary. No automatic legacy database conversion or deletion occurs here.

## Verified report publication (v2)

The primary local and Redis workers now build reports from the active completed
snapshot for each source lane. On publication the worker reads the original
content-addressed lane artifacts and checks their hashes, URLs, provider,
retrieval times, payloads and run-scoped evidence records. It recomputes
financial and technical outputs before rendering them. A missing or changed
artifact, mismatched calculation or wrong citation blocks publication. Previous
report versions remain immutable. Source outages can still produce a partial
report when a quote is available. A failed quote blocks report creation.

The React decision brief links to its sources. In **Report section → fundamentals**,
expand **Filing inputs** for tag, amount, unit, period, filing form, accession,
filing date and acceptance time when available. SEC links open the company
facts dataset. Accessions and tags identify the records within it. The API
returns these fields under each finding's `numeric_claims[].inputs`. Old reports
without the new fields remain readable. Raw evidence and interim snapshots
are separate from the verified publication.

- Input selection uses annual USD US-GAAP facts from 10-K and 10-K/A filings
  plus explicitly labelled synthetic annual fixtures. The latest eligible
  filing wins per field. An amendment or changed value is flagged. Equal-date
  conflicts are withheld. No quarterly substitution occurs. Revenue anchors
  fiscal years, duration inputs must match its start and end dates, and
  balance-sheet inputs must be instant observations. Comparisons across
  nonconsecutive year ends are withheld.
- Filing and acceptance times must be available by retrieval. A same-day
  filing without an acceptance timestamp is deferred. These are latest
  eligible figures at collection time, potentially revised. Never use them
  as historic vintages without a separate point-in-time dataset.
- Free cash flow is operating cash flow less the absolute value of purchases
  of property, plant and equipment. Percentages are stored as fractions.
  Missing or zero denominators retain explicit unavailability reasons.
- Historical market observations older than seven days and fiscal periods
  ending more than 550 days ago get age notices. A live annual input snapshot
  retrieved more than 550 days ago cannot support a fresh numerical claim.
  These conservative display policies are engineering choices, not validated
  exchange calendars. Fixed synthetic samples remain visibly marked.
- Verification checks internal agreement with captured sources. It cannot
  establish whether the upstream filing is correct or detect a calculation
  bug shared by both passes. Independent arithmetic fixtures cover that risk.

Both cancellation endpoints write the job, run, active step and cancellation
event in a single transaction. In-flight requests may finish. Late worker
completion or failure cannot reverse the cancelled job. Retry creates a new
job on the same run, reusing successful lanes. Repeated retry requests on
an already pending run return HTTP 409. Recovery skips superseded jobs.

The legacy CLI uses the source-backed assessment and historical technical
report already used by Flask. Indicator labels describe conditions. The CLI
withholds experimental projections and in-sample confidence, and no longer
uses provider homepages as fundamental citations. The unverified legacy
executor functions remain available for compatibility and controlled research.
