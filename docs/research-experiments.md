# Research experiment log

## Milestone 1 • 2026-12-30 • Baseline

[Protocol and commands](research-evaluation.md) · original Git revision
`7c0f3e00bbf8f132f514cd8bfb9557baaad8df97` · macOS 15.3 arm64 · Python
3.12.13 · Node 22.14.0 · npm 10.9.2. No product behavior changed. The
modified column for all experiments is pending a later milestone.
Raw development runs are local, under `data/runtime/research/`, with UTC
identifiers 104904899880, 104927749295 and 104940106697 on the date above.

### M1.1 • Retrieval discrimination

**Problem and hypothesis.** The original six-query regression gate gives both
lexical and scripted hybrid modes perfect recall and MRR. Real annotated
sentences, rows and pages should reveal harder cases.

**Change and setup.** Retain the existing gate. Add an independent development
evaluation of unmodified lexical search, using three verified upstream editions
and fictional packets. Three isolated process runs produced identical scores.
Intervals below reflect sampled groups, not additional observations from repeats.

| Sample | Queries | Groups | P@3 | Recall@3 (95% interval) | MRR@3 | nDCG@3 |
|---|---:|---:|---:|---:|---:|---:|
| Synthetic answerable | 84 | 12 | .353 | .887 (.869–.905) | .833 | .794 |
| FinQA | 30 | 20 | .244 | .617 (.431–.806) | .617 | .593 |
| TAT-QA | 30 | 30 | .311 | .933 (.833–1.000) | .844 | .867 |
| FinanceBench | 30 | 6 | .233 | .600 (.500–.733) | .478 | .495 |

**Decision.** Retain separate source scores. One of 207 TAT-QA records failed
index validation and stayed in the evaluation. No rejections occurred among
144 synthetic, 864 FinQA or 35 FinanceBench records. The small company count
makes FinanceBench intervals particularly uncertain. TAT-QA is limited to
paragraph questions. A three-slot denominator caps precision at one third
for a single relevant document. These outcomes do not measure financial
answer correctness, live data quality or the advantage of dense retrieval.

### M1.2 • Answer availability and evidence

**Problem and hypothesis.** Exact extraction tests cannot show whether the
default application answers questions with models disabled.

**Change and setup.** POST all 120 synthetic development cases per process
to FastAPI with pre-indexed source packets. Do not provide gold labels to the
application. Measure the completed event with the test client.

**Result and decision.** All 120 returned disabled in each run. No answers or
citations were emitted. Numeric and grounded successes were 0/84, coverage
was zero, citation precision undefined and explicit correct abstentions 0/36.
Median request times were 4.75, 4.94 and 4.67 ms. Retain as an availability
control. Reject use as an LLM accuracy benchmark. There were no model calls
or inference charges. Live token usage and model costs remain unknown.

### M1.3 • Worker completeness, consistency and latency

**Problem and hypothesis.** The existing parallel fixture benchmark omits analysis,
charting and report persistence. Repeated application requests may expose
startup costs and unstable summaries.

**Change and setup.** Use the actual durable worker synchronously with the
versioned synthetic AAPL collector, a fresh database and fresh Matplotlib cache
per process. Hold all inputs fixed. Keep generated run IDs.

| Run | First ms | Warm median ms (95% interval) | Warm p95 ms | Serial runs/s | Unique briefs / 21 |
|---|---:|---:|---:|---:|---:|
| 1 | 6430 | 88.22 (84.62–89.96) | 90.62 | 11.43 | 21 |
| 2 | 6462 | 85.90 (85.31–87.93) | 102.71 | 11.26 | 21 |
| 3 | 6457 | 84.32 (83.76–86.94) | 91.26 | 11.63 | 20 |

All 63 normal jobs completed with eight expected section titles and eight
correct snapshot values. Snapshot agreement does not verify rendered claim
links. Warm stage medians ranged from 28.2–28.8 ms for collection, 38.6–40.1
ms for analysis and 1.8–1.9 ms for reporting. The first run spent 6,377 ms
in analysis including chart creation. The isolated cache exaggerates repeated
startup cost on machines that reuse font caches.

**Failure control.** Inject a single collector timeout per lane in six
additional jobs per process. All 18 failed, 15 retained a partial report.
Only quote outages had no report. This measures the worker's response to
exceptions, without provider network retries or production outage probabilities.

**Decision.** Retain the worker test alongside the narrower existing benchmark.
Track ordered brief hashes separately from fact agreement. Investigate stable
ordering before parallelization. No speedup or causal startup attribution yet.

### M1.4 • SEC concept coverage

**Problem and hypothesis.** Synthetic normalized inputs can conceal omissions
in provider parsing. Feed two years of ten raw USD concepts into the original
SEC normalizer, annual mapper and calculator. Compare against ten independent
targets including operating cash flow less capital expenditure.

**Result and decision.** The parser retained 10/20 observations. Four targets
matched, namely revenue, revenue growth, ROE and capital expenditure to revenue.
Gross and operating margins, current ratio, stock compensation to revenue,
free cash flow and its growth were unavailable. Retain the probe for milestone 2.
The denominator is ten computable targets in this fixture. The initial audit
counted all 15 exposed fields, including fields without inputs. Neither ratio
estimates coverage across real companies.

### M1.5 • Search scaling

**Problem and hypothesis.** Search deserializes metadata for unrelated runs.
Add unrelated matching paragraphs through the real index while keeping the
same one-record answer. Run two warmups and 20 timed queries at each size.

| Extra paragraphs | Median ms (95% interval) | p95 ms |
|---:|---:|---:|
| 0 | .122 (.119–.181) | .277 |
| 1,000 | 3.777 (3.691–3.857) | 3.960 |
| 10,000 | 43.206 (41.593–45.750) | 52.120 |

**Decision.** Retain this workload and verify result isolation on every call.
It stresses both global term matches and metadata scans. It cannot separate
their costs yet. These timings use the production index insertion path and
replace the audit's hand-populated diagnostic for future comparisons.

### Regression gate

`make check` passed with 438 Python tests, seven optional skips, 89.65% replacement
line coverage, 74.48% branch coverage, 39 frontend tests, lint, types and build.
Six scaled-service tests and one optional Chroma test skipped. Browser release,
real providers, trained embeddings and model weights were outside this run.
The reserved 140 cases underwent structural checks only. No optimization or
held-out scoring occurred.

## Milestone 2 • 2026-12-30 • Financial correctness and reliability

Reference `7c0f3e00bbf8f132f514cd8bfb9557baaad8df97`. Reproduce the paired
development comparison after the public data setup in the [protocol](research-evaluation.md).

```sh
.venv/bin/python -m benchmarks.compare_development
.venv/bin/python -m pytest --no-cov tests/test_milestone_financials.py tests/test_api.py tests/test_main.py
make check
```

The comparison copies the current src tree and settings once, archives the
reference from Git, checks equal lockfiles and runs the unchanged v1 harness
in fresh processes with separate plotting caches. The local output directory
`data/runtime/research/paired-20261230T110150739105Z/` contains input digests,
per-query rankings, job outcomes and stage timings. Execution order was
original/candidate, candidate/original, original/candidate on the same Mac.
This is a local timing sample with possible background system load. Neither
arm invoked models or live providers. No held-out scoring was performed.

### M2.1 • SEC input and calculation ablation

**Problem and hypothesis.** The source parser drops concepts expected by the
mapper, while the mapper omits a computation despite available cash flow
inputs. Fixing either component in isolation should recover different outputs.

**Setup.** Run the frozen financial_probe on disposable exports of the
reference with the shared domain/sec_concepts.py definitions. Replace only
providers/sec.py for the parser arm or only analysis/sec_periods.py for
the mapper arm. The combined arm is the current application. All arms use
identical two-year company-facts records and expected values.

| Arm | Normalized / 20 | Exact metric matches / 10 |
|---|---:|---:|
| Original | 10 | 4 |
| Expanded parser alone | 20 | 8 |
| Annual mapper alone | 10 | 6 |
| Combined | 20 | 10 |

**Decision.** Retain both. The parser recovers gross margin, operating margin,
current ratio and stock compensation to revenue. The mapper adds free cash
flow and its growth. The ten matches apply only to this fixture. They do not
cover every field in the financial engine. A separate offline transport test
exercised the live SEC adapter through the durable worker and report endpoint,
including a non-UTC acceptance timestamp. No live issuer coverage claim follows.

### M2.2 • Claim verification and temporal eligibility

**Problem and hypothesis.** Evidence-link presence alone allowed writes after
a saved value or its supporting evidence changed. Re-reading hashed source
records and recomputing each calculation should catch disagreements.

**Setup and results.** In separate fresh SQLite runs alter exactly one item
immediately before report publication. The seven cases in
`test_changed_snapshots_and_artifacts_cannot_publish` change unit, numeric
value, display, evidence ID, source URL, artifact contents or technical trend.
Replay the same test function on an original source export, omitting the two
unused imports for the new mapper and benchmark. The original blocked only
the unknown ID (1/7). The candidate blocked all seven and published no new
report. Some original mutations affected only a snapshot, so six accepted
jobs do not imply six incorrect rendered numbers.

**Decision.** Retain the gate. New reports expose the exact input tags,
accessions, dates and amounts via FastAPI and React. The verifier rejects
future observations and claims and distinguishes periods, instruments, runs
and units. Same-date source conflicts are withheld. Annual amounts use
the latest eligible filing per field and label revisions. This does not
independently audit upstream values or eliminate shared formula errors.

### M2.3 • Repeatability and measured overhead

**Problem and hypothesis.** UUID order changed the original brief. A fixed
section order and active snapshot selection should stabilize the same evidence.
Additional source reads and recomputation may add latency.

| Pair | Warm median ms, original → candidate | Warm p95 ms, original → candidate | Distinct briefs per 21 runs |
|---|---|---|---|
| 1 | 84.20 → 88.13 | 89.83 → 95.47 | 21 → 1 |
| 2 | 86.31 → 90.10 | 96.26 → 98.40 | 21 → 1 |
| 3 | 86.17 → 90.13 | 93.85 → 98.27 | 20 → 1 |

**Decision.** Retain the consistency and verification changes. Mean paired
increase in warm medians was 3.89 ms. Resampling three paired process deltas
using the frozen estimate function gave a descriptive 95% interval of
3.79–3.96 ms. Three pairs are too few to extrapolate that interval. The report
stage alone rose from 1.80–1.86 ms to 6.06–6.17 ms. Serial throughput fell
from 11.25–11.74 to 10.85–11.20 runs/s. This is an explicit cost of the
combined changes. There is no speedup claim. The cold range was 6.26–6.43 s
original and 6.37–6.55 s candidate. Model calls and inference charges were
zero in both arms. Actual model token efficiency remains untested.

Both arms completed 63/63 normal jobs with all eight expected sections and
eight checked snapshot values. Both detected all 18 injected outages and
kept 15 partial reports. All development rankings and retrieval metrics
were unchanged, including the 30 cases from each public benchmark. All
synthetic Q&A requests still returned disabled. No retrieval or model
quality improvement is attributed to this milestone.

### M2.4 • Cancellation and legacy behavior

**Problem and hypothesis.** A job cancellation could leave its run pending,
and a late failure could overwrite a cancellation. Share one transactional
state change and condition final transitions on an active job.

**Results and decision.** Retain the shared transition. The original pending
run after job cancellation is now cancelled. Tests also cover a timeout after
cancellation, duplicate retries, final-step cancellation and recovery after
supersession. A first retry implementation raised the API exception inside
the transaction and returned 500 for a duplicate retry. Moving the conflict
response outside restored HTTP 409, keeping admission atomic. These tests
exercise SQLite. Real Redis and Postgres were unavailable.

The legacy CLI now uses the grounded Flask assessment and historical report.
Two former characterization expectations were intentionally replaced because
they required provider-homepage citations and an unvalidated forecast image.
Tests cover exact dataset links, chart compatibility, withheld forecasts and
descriptive indicator labels for both legacy technical implementations.
Experimental methods remain callable outside the published report.

### Regression gate

`make check` passed. 455 Python tests passed with seven optional skips,
replacement coverage reached 90.08% lines and 75.82% branches, and 40 React
tests passed. Lint, formatting, type checks and production build passed.
Scaled services, Chroma, live providers, browser release tests and trained
models were outside this run. The v1 benchmark files and Git baseline remain
unchanged.

## Milestone 3 • 2026-12-30 • Scoped retrieval and local hybrid search

The reference remains `research-baseline-v1` (7c0f3e0). The immediate
predecessor is 466f59f. The v1 cases, splits, labels and scoring code are
unchanged. All ranking work below used development data only. These are
offline evidence retrieval tasks. No paid services, neural embeddings,
chat inference, GPU or live financial requests were used.

### M3.1 • Search scaling and isolation

**Problem and hypothesis.** Every query read and decoded the entire index,
including other companies and future observations. Moving eligibility into
SQLite should make query time depend more on eligible passages. Keep the
same FTS index and scoring so eligibility can be tested independently.

**Experiment.** Run the frozen `benchmarks.research.probes` module at
466f59f and the candidate in separate temporary directories with the
same interpreter, empty provider configuration and local source first on
PYTHONPATH. Alternate AB, BA, AB in fresh processes. Each cell uses two
warmups and 20 timed queries per process. One matching target stays fixed
as other runs accumulate matching paragraphs. The probe fails if the target
is lost or an unrelated result escapes. With one eligible row, reranking
cannot affect this comparison.

| Unrelated passages | Previous p50 ms by pair | Final p50 ms by pair | Final p95 range ms | Mean paired change ms (95% interval) |
|---:|---|---|---|---|
| 0 | .095, .100, .095 | .125, .121, .125 | .137–.140 | +.027 (+.021 to +.030) |
| 1,000 | 3.140, 3.156, 3.128 | .144, .141, .143 | .155–.218 | −2.999 (−3.015 to −2.985) |
| 10,000 | 38.138, 34.081, 33.962 | .247, .273, .250 | .261–.345 | −35.137 (−37.890 to −33.712) |

**Failed approach.** Matching each eligible FTS row ID via IN scaled well
across unrelated runs, but reopened postings repeatedly on multiword queries.
With the compact reranker the first two paired synthetic search medians were
1.096 and 1.098 ms against .476 and .516 ms originally. In a separate warm
SQL-only diagnostic over the same 84 questions in three passes, one range
scan reduced medians from .606–.613 to .069–.071 ms with identical ID lists.
Keep the range scan. Reapply all predicates inside the bounds before LIMIT,
including when another run's rows are interleaved. Recheck returned metadata
including vector IDs. Backfill the new table transactionally on first open.

**Limits.** The extra scope lookup costs about 27 microseconds on an otherwise
empty index. At 10,000 unrelated matches serial throughput rose from 26–29
to 3,460–4,013 searches/s. These are warm local SQLite measurements. The
three-pair bootstrap intervals are descriptive. Sparse interleaving, very
large individual runs, cold migration cost and concurrent load remain
unquantified. FTS document frequencies are still global.

### M3.2 • Which ranking changes help?

**Problem and setup.** BM25 missed relevant evidence, particularly on
FinanceBench. Test term coverage against latent semantic analysis (LSA),
fusion and other one-variable changes. Use exactly the v1 admitted passages,
timestamps, questions and relevance sets. Rank 12 passages unless varied,
score the first three distinct evidence records and retain failed targets
in denominators. There are 84 answerable invented questions and 30 each
from FinQA, TAT-QA (paragraph subset) and FinanceBench (enriched packets).
These local adaptations are not official leaderboard tasks.

Each cell gives recall@3 / reciprocal rank@3. The left data column is
synthetic. The remaining three use public financial documents.

| Method | Synthetic | FinQA | TAT-QA | FinanceBench |
|---|---|---|---|---|
| BM25, 1,200 characters | .887 / .833 | .617 / .617 | .933 / .844 | .600 / .478 |
| Depth 4 | .887 / .833 | .617 / .617 | .933 / .844 | .567 / .467 |
| Depth 24 | .887 / .833 | .617 / .617 | .933 / .844 | .600 / .478 |
| 600 characters | .887 / .833 | .617 / .617 | .933 / .844 | .600 / .511 |
| 2,400 characters | .887 / .833 | .617 / .617 | .933 / .844 | .600 / .489 |
| Split query, share 12 slots | .887 / .833 | .617 / .639 | .933 / .844 | .633 / .478 |
| Suppress repeated passage text | .887 / .833 | .633 / .617 | .933 / .844 | .600 / .478 |
| Dense LSA only | .857 / .788 | .500 / .472 | .967 / .778 | .750 / .567 |
| BM25 + LSA via RRF | .923 / .839 | .583 / .533 | .933 / .806 | .683 / .517 |
| RRF + term coverage | .905 / .817 | .667 / .622 | 1.000 / .889 | .667 / .556 |
| **BM25 + term coverage** | **.905 / .841** | **.633 / .622** | **.967 / .894** | **.667 / .533** |

**Uncertainty.** Paired differences for the default against BM25 use 1,000
cluster bootstrap draws (seed 1729). The 95% recall change intervals were
[.000, .036] synthetic, [.000, .063] FinQA, [.000, .100] TAT-QA and
[.000, .138] FinanceBench, over 12, 20, 30 and 6 clusters respectively.
All include zero. These exploratory comparisons informed selection and
cannot establish generalization. Repeated deterministic rankings do not
increase sample size.

**Decision.** Keep 1,200 characters. Neither alternative improved recall.
Retain exact retry deduplication. Suppressing identical text across documents
could hide independent sources. Keep bounded chat decomposition and rerank
12 per subquery before selecting four. The split experiment used an equal
total candidate budget and does not directly measure that combined chat
path. Preserve the eight-passage context ceiling. Term coverage counts
distinct query terms after excluding common words and preserves the order
between publication vintages. It improved all four point estimates. Reject
the first scikit-learn tokenizer for default search because importing it on
demand dragged first-pass synthetic throughput to 92–106 searches/s including
startup. The default uses a local regex and a short common-word list.

**Hybrid trade-off.** Fit TF-IDF plus truncated SVD per eligible packet
without labels or queries. Use up to 32 dimensions and half the passage
count, seed 1729, cosine and reciprocal rank fusion with constant 60.
Dense-only retrieval lost FinQA recall. Fusion alone also hurt FinQA.
Adding coverage recovered much of that loss and improved TAT-QA. It reduced
synthetic MRR relative to the default. Keep hybrid opt-in for small scopes
only, with fallback outside 2–512 passages. This limit bounds work and
was not optimized. LSA is a corpus-derived linear projection. Pretrained
sentence embeddings and persisted Chroma were unavailable in this environment.

| Development set | Default warm p50 / p95 ms | Hybrid warm p50 / p95 ms |
|---|---|---|
| Synthetic | .276 / .355 | 1.311 / 1.388 |
| FinQA | .515 / .744 | 2.013 / 2.409 |
| TAT-QA | .352 / .511 | 1.485 / 1.954 |
| FinanceBench | .862 / 1.390 | 4.920 / 5.959 |

One warmup per method and question precedes three alternating measurements.
Each repeat must reproduce every passage. Timing includes SVD fitting.
To reproduce with the pinned public files described in research-evaluation.md,
run from the repository root with the project environment installed.

```sh
root=$PWD
work=$(mktemp -d)
(cd "$work" && env -i PATH="$PATH" HOME="$HOME" PYTHONPATH="$root/src:$root" \
  "$root/.venv/bin/python" -m benchmarks.retrieval_ablation)
.venv/bin/python -m benchmarks.compare_development
```

### M3.3 • Reporting periods and availability

**Problem and hypothesis.** The worker assigned the filing type to quotes
and statements and indexed only the live collector's ten-fact summary.
Index eligible normalized facts individually under the original evidence
ID. Separate reporting date, filing publication and collection time. Expose
filters and a model-free search action through the existing chat endpoint
and React history.

**Controlled fixture.** A synthetic worker test supplies an abbreviated
excerpt without the requested compensation tag. The excerpt-only path
has zero matching terms. The new search returns both 2024 accessions,
including a revision, and excludes the future value, earlier period and
unavailable snapshots. A cutoff after filing but before collection returns
zero. These are deterministic integration checks. They do not measure
real filing availability or answer quality. Retain the projections with
explicit vintage labels. Existing indexes keep historical labels and need
fresh collection for the new metadata.

### M3.4 • Paired regression against the original implementation

Run `paired-20261230T111603326229Z` alternated the untouched Git reference
with the combined M2 and M3 source in three isolated process pairs using
the same locked environment. Candidate source SHA-256 was
`6973b292a3572d4e742f99b3a76561f40dee9ce2aaa7932da310a1f970ae10bc`.
Local JSON lives under the ignored research runtime directory. The source
digest was rechecked after measurement. All 96 precision, recall, MRR and
nDCG estimates including intervals matched the corresponding isolated
BM25 or default ablation arm across six processes and four sets.

| Median latency range in ms | Original | Candidate |
|---|---:|---:|
| Synthetic retrieval | .495–.527 | .333–.357 |
| FinQA retrieval | 1.999–2.086 | .576–.643 |
| TAT-QA retrieval | .746–.818 | .408–.423 |
| FinanceBench retrieval | 1.778–1.983 | .881–.932 |
| Synthetic disabled Q&A endpoint | 4.814–4.993 | 4.999–5.115 |
| Warm complete synthetic workflow | 85.16–86.34 | 88.94–92.99 |

Retain the additional metadata and source checks despite the small endpoint
cost. The full workflow comparison includes M2 verification and the new
collection work, so it cannot isolate the attribution of that overhead.
Each arm completed 63/63 normal jobs with full section coverage and 8/8
metric matches, detected all 18 injected failures and retained 15 partial
reports. Each candidate process produced one distinct brief against 21
originally. All 120 synthetic Q&A requests per process remained disabled
in the frozen evaluation. Passage search is separately tested. No conclusion
about generated answers follows from the ranking improvements.

### Regression gate

`make check` passed with 460 Python and 41 React tests, 90.18% replacement
line coverage and 76.07% branch coverage. Formatting, lint, type checking
and production build passed. Six real PostgreSQL/Redis tests and one Chroma
test skipped. Browser release tests were outside this run. The original
baseline tag and all frozen v1 files are unchanged. No held-out scoring
or model-quality evaluation was performed.

## Milestone 4 • 2026-12-30 • Adaptive orchestration

The immediate predecessor was f6ab60e. The original reference remains
7c0f3e0. No benchmark v1 files, held-out cases or scoring rules changed.
All experiments ran locally on CPU with no model calls or paid requests.
The legacy agent functions mix live discovery and inference. Replaying
them with invented answers would not test reasoning. The comparisons
below separate deterministic analyst dispatch, worker scheduling and
development query coverage. No Ollama executable or installed Ollama
model was available for a matched live comparison.

### M4.1 • Does specialist dispatch add value?

**Problem and hypothesis.** Independent technical and financial work
could benefit from concurrency. The main pipeline already exchanges
normalized snapshots with verified evidence IDs. Test the existing
`FundamentalAnalystNode` and `TechnicalQuantAnalystNode` before adding a
second layer of analysts to that pipeline.

**Method.** `benchmarks.analyst_ablation` builds one shared context per
invented equity (AAPL, MSFT, NVDA) from synthetic-v1. It computes normalized
observations once, outside timing. Each arm gets the same four observations.
The single analyst packages them in one typed finding. The existing nodes
package them separately in sequence, via a warm two-thread pool or only for
the requested financial, technical or combined topic. All arms apply the
same final requested-claim selection. Check gross margin, revenue growth
and five- and twenty-day moving averages against independent arithmetic
and exact synthetic evidence IDs. The initial test expected the unit label
`ratio`. Inspection of MetricResult confirmed fractional storage with
`percent` display units, so the test expectation was corrected before timing.

Rotate arm order, discard one warmup per case and time 100 passes over nine
cases. Intervals resample repeat indices with all nine cases together using
the v1 bootstrap (1,000 draws, seed 1729). They describe timing variation.

| Dispatch | Node calls | Median µs (95% interval) | Exact requested claim checks |
|---|---:|---:|---:|
| Single deterministic analyst | 900 | 5.21 (5.13–5.29) | 2,400/2,400 |
| Existing specialists, serial | 1,800 | 7.29 (7.25–7.29) | 2,400/2,400 |
| Existing specialists, threaded | 1,800 | 24.75 (24.50–25.04) | 2,400/2,400 |
| Requested specialists only | 1,200 | 5.38 (5.29–5.46) | 2,400/2,400 |

**Decision.** Reject threading these lightweight calculations and adding
extra analyst passes to the report. Routing removed one-third of specialist
calls but showed no advantage over one analyst on this task. The repeated
claims represent 24 distinct checks per pass. This measures packaging
and dispatch, with no assessment of narrative quality, financial reasoning
or real-market accuracy. Keep the existing typed snapshots and independent
report verification as the handoff between stages.

### M4.2 • Where can the primary worker save time?

**Problem and hypothesis.** ResearchPipeline.collect always traversed six
sources serially. A price request triggered chart rendering, SEC work and
news. The live collector already shares the market response across three
lanes and filing metadata across two. Overlap only the independent feed
with SEC to avoid duplicating those requests. Route both source collection
and downstream calculations by the requested evidence.

**Setup.** `benchmarks.workflow_ablation` runs a 2×2 comparison on the same
candidate build. Six synthetic queries cover price, fundamentals, technical
conditions, news, a combined request and an ambiguous request. Each uses
the same underlying AAPL synthetic-v1 evidence and common resource limits.
The full arms omit the routing hint. The requested sections used for scoring
remain fixed. Inject 20 ms waits for each SEC lane and 35 ms for news.
After one full warmup, rotate order across eight blocks of six requests per
arm. Time POST, durable execution and GET latest report. Check the exact
section set, requested findings, values, inputs and citations after replacing
run-local IDs with their exact URLs. Check for duplicate collector calls.
Bootstrap complete blocks with the same v1 settings. The p95 uses nearest
rank. Throughput is serial jobs per second.

| Worker mode | Median ms (95% interval) | p95 ms | Jobs/s | Collector calls | Matched requested sections |
|---|---:|---:|---:|---:|---:|
| Full, serial | 185.34 (184.10–186.54) | 200.13 | 5.35 | 288 | 224/224 |
| Full, overlapping feed | 140.26 (139.42–143.90) | 163.42 | 6.99 | 288 | 224/224 |
| Routed, serial | 86.88 (78.19–93.88) | 185.80 | 10.17 | 184 | 224/224 |
| Routed, overlapping feed | 91.68 (81.93–98.41) | 142.11 | 11.57 | 184 | 224/224 |

**Interpretation.** Relative to full serial, mean paired savings were
43.65 ms (40.30–47.02) for overlap alone, 88.43 ms (85.68–91.62) for routing
alone and 100.30 ms (95.06–103.97) together. Routing cut lane calls by
36.1%. Those counts are collector invocations, not network calls. The combined
arm had a worse median than routing alone, although its p95 and throughput
improved. Only two of six routed cases could overlap. Across all cases the
paired mean benefit of adding overlap to routing was 11.88 ms (7.66–15.35).
The combined finance/news case fell from 139.73 to 102.45 ms median.
Timings include storage and scheduling jitter. Simulated waits cannot
establish live speedup. The workload is deliberately rich in short prompts.

**Decision.** Retain question-directed execution and bounded feed overlap.
Keep custom collectors serial by default. A barrier test exercising the
actual live adapter with offline transports confirmed five distinct HTTP
requests for a financial/news query with the HTTP cache disabled. It charged
three job steps, five lanes, five HTTP attempts and one article to the run.
Additional tests cover a timed-out feed, partial publication, failure-only
retry, quota propagation and cancellation with a fetch in flight.

### M4.3 • Routing coverage outside short requests

**Problem and experiment.** A short vocabulary initially narrowed none of
the 174 answerable v1 development questions. It also narrowed 12 ambiguous
margin questions. Inspect only development inputs. Recognize explicit
financial phrases, fiscal years, arithmetic and unit modifiers, and require
a named margin type. Unknown terms keep the full plan. Evaluate selection
frequency separately from retrieval, since these datasets provide evidence
labels but no gold orchestration plans.

| Development input | Narrow plans | Without statement access |
|---|---:|---:|
| Invented, answerable | 84/84 | 0 |
| Invented, unanswerable | 0/36 | 0 |
| FinQA | 1/30 | 0 |
| TAT-QA | 0/30 | 0 |
| FinanceBench | 0/30 | 0 |

**Decision and limits.** Keep conservative fallback and make the planned
work visible. The invented questions reuse templates. Long public questions
often include company names, instructions and specialized topics outside
the vocabulary. Only 1/90 public questions narrowed, so do not extrapolate
the short-query savings to this population. Having statement access does
not establish that a particular issuer, period or answer is available.
The question is a routing hint. It does not trigger model generation.
See [worker behavior](replacement-workflow.md#question-directed-collection).

### M4.4 • Original comparison and regression gate

The frozen v1 process comparison `paired-20261230T112505878616Z` used
candidate source digest
`722f3693a7a8e6fb7369b425e68cc407074a4c4b754fec2f1d91f7df786651e9`.
The measured source digest matched the final application files. Both
arms completed 63/63 standard jobs with all eight sections and 8/8 checked
values, detected all 18 injected failures and kept 15 partial reports.
Original warm medians were 89.98, 85.26 and 85.61 ms against 88.46, 88.44
and 87.87 ms. There is no consistent default full-run speedup. This replay
uses neither configured feeds nor focused requests. Candidate brief counts
remained one per process versus 21 originally. Every ranked development
list and aggregate retrieval metric matched M3. There was no held-out
scoring, live inference or model token usage.

To reproduce, use the saved v1 public inputs and the existing environment.
The temporary working directory avoids loading repository provider settings.
The test API limit accommodates the paired replay without changing the
persistent per-run limits.

```sh
.venv/bin/python -m benchmarks.analyst_ablation
root=$PWD
work=$(mktemp -d)
(cd "$work" && env -i PATH="$PATH" HOME="$HOME" API_REQUESTS_PER_MINUTE=10000 \
  PYTHONPATH="$root/src:$root" "$root/.venv/bin/python" -m benchmarks.workflow_ablation)
.venv/bin/python -m benchmarks.compare_development
make check
```

`make check` passed with 475 Python tests, 42 React tests, 90.26% replacement
line coverage, 76.28% branch coverage, lint, formatting, type checks and
production build. Six PostgreSQL/Redis integration tests and one optional
Chroma test skipped. Browser release checks and real providers were outside
this run. The original Git tag and frozen v1 benchmark files remain intact.

## Milestone 5 • 2026-12-30 • Inference and evidence context

### M5.1 • How much of the prompt is necessary?

M4 (`a48e88f`) serialized complete index records for up to eight passages.
That repeatedly sent run IDs, URLs, hashes and citation fields that the
server already resolves. A passage count also leaves request size variable.
We tested whether removing redundant metadata could preserve evidence while
lowering input work. Captured the actual M4 system and user messages after
development indexing and retrieval, before any generation. The capture hook
interrupts dispatch and supplies no answers. Scoring keys remain outside
the messages. Verified the same instruction, ordered IDs and full text
during projection. No scoring changes or held-out execution.

Mean Qwen ChatML input tokens, including turn markers. The last column
shows paired savings for the retained projection with 95% percentile
intervals from 1,000 packet bootstrap draws (seed 1729).

| Development set | Cases / packets | M4 | Projected | Also shorten IDs | Saved with projection |
|---|---:|---:|---:|---:|---:|
| Synthetic | 120 / 12 | 1722.08 | 688.74 | 470.18 | 1033.33 [1021.56, 1044.60] |
| FinQA | 30 / 20 | 2152.20 | 958.53 | 705.37 | 1193.67 [1075.78, 1300.38] |
| TAT-QA paragraphs | 30 / 30 | 1847.97 | 913.83 | 718.33 | 934.13 [852.87, 1007.17] |
| FinanceBench enriched | 30 / 6 | 3344.03 | 1809.57 | 1485.10 | 1534.47 [1407.50, 1742.19] |

Retained compact JSON with the ticker once, local source labels, full chunk
IDs, kind, section, dates, period and text. This still changes model-visible
information, including URL cues. We cannot assume equivalent answers.
The 12 KiB content guard would have blocked one original prompt (maximum
13,850 bytes) and blocked zero projected prompts (maximum 10,911).
It abstains before model charging instead of dropping potentially material
evidence. Bytes bound the payload content independently of tokenizer.
Templates, output and any schema need separate headroom.

### M5.2 • Can a small CPU model return usable citations?

Ran Qwen2.5-0.5B-Instruct Q4_K_M through llama.cpp locally, four CPU
threads, zero GPU layers, 8192 context, greedy decoding, seed 1729.
Each experiment used six synthetic development questions (indices
0, 2, 6, 10, 15, 27) and the first two of each public set. One warmup,
alternating arm order by case, reversed on repeat, reset between calls.
Five comparisons × two arms × twelve cases × two passes = 240 measured
generations. Repeats measure timing variability and duplicate observations.
Only 12 unique questions were sampled. Each arm had the same 192-token
output ceiling for CPU feasibility, below the application's 1,500.
Truncation can invalidate otherwise useful answers. No paid inference or
external model service. Hardware and electricity costs were not estimated.

We counted a cited generation only when every span passed draft parsing,
ID lookup and exact substring verification. Hits count distinct cited
evidence records matching the question's reference set per generation.
This does not verify interpretation, numerical answers or reasoning.
These are development probes on indexed packets, outside official benchmark
leaderboards. Timing covers local completion including grammar construction,
excluding retrieval and tokenization. Runs shared a development machine,
including some concurrent checks during the last two comparisons.

| Experiment and arm | Mean in / out tokens | Median ms (pass 1 / 2) | Calls/s | At ceiling / 24 | Cited or selected / 24 |
|---|---:|---:|---:|---:|---:|
| Short IDs • M4 | 2061 / 47 | 2571 / 2631 | 0.32 | 0 | 0 |
| Short IDs • projection + aliases | 616 / 98 | 1510 / 1632 | 0.68 | 4 | 0 |
| Quote grammar • M4 | 2061 / 109 | 3947 / 4275 | 0.20 | 4 | 6 |
| Quote grammar • projection + aliases | 616 / 54 | 1383 / 1432 | 0.59 | 2 | 0 |
| ID selection • unconstrained | 600 / 16 | 544 / 547 | 1.39 | 0 | 20 |
| ID selection • grammar | 600 / 8 | 679 / 647 | 1.37 | 0 | 24 |
| Full IDs projected • ordinary | 867 / 98 | 1918 / 2663 | 0.45 | 10 | 0 |
| Full IDs projected • grammar | 867 / 180 | 4460 / 4856 | 0.21 | 18 | 2 |
| Direct • M4 | 2061 / 47 | 3918 / 3513 | 0.24 | 0 | 0 |
| Direct • retained projection | 867 / 98 | 2872 / 2065 | 0.39 | 10 | 0 |

The direct comparison saved a mean 1,640 ms per attempt (paired 95%
interval 161–3,182 ms, eight source/packet clusters with both repeats
kept together, same bootstrap as M5.1). Both arms failed validation
on all 12 synthetic and 12 public generations. Output tokens increased
and more responses exhausted the experimental ceiling. Retain the
measured input reduction and size guard. There is no evidence here for
a faster **valid** answer or for deploying this model as a default.
A matched run with a more capable model and the application's full
output allowance remains an open validation step.

Rates are serial calls per second including rejects. The first two
comparisons change both metadata and chunk IDs. The last isolates projection
with the original chunk IDs. Compare timing within pairs. The output length
changes with the model response, so elapsed time includes that effect.

* **Reject short IDs.** The savings were larger but the grammar comparison
  lost all six valid synthetic outputs (four of six citations relevant).
  Neither grammar arm in that pair produced a valid public answer.
* **Reject forcing the schema.** With the projected prompt it raised accepted
  outputs from zero to two. Both were the same TAT-QA case, each citing one
  relevant and one unrelated record. All synthetic, FinQA and FinanceBench
  attempts failed. Median time increased from 2,294 to 4,512 ms and
  18/24 hit the output ceiling. Keep independent exact-quote validation.
* **Reject ID-only generation.** A shorter contract let the server resolve
  whole passages, but both variants selected evidence on all four repeated
  unanswerable trials. Synthetic reference hits were 6/20 cited records for
  each. Unconstrained versus constrained hits were FinQA 0/4 versus 0/4,
  TAT-QA 2/2 versus 2/4 and FinanceBench 0/2 versus 2/4. Structural
  compliance obscured weak evidence selection. No claims were generated
  by this diagnostic.

### M5.3 • Application integration and accounting

FastAPI applies the guard before dispatch and returns measured message
bytes, passage count, configured model and provider usage metadata on
valid turns. React displays those fields in history. Missing token counts
remain unknown. The locked langchain-ollama 0.3.10 forwarded the old
top-level num_predict argument to ollama 0.6.2, whose AsyncClient.chat
signature rejected it. Binding the request with temperature and num_predict
inside options succeeded. Retain this correction. No Ollama server or
Groq call was exercised. Injected clients verify request shape, history,
provenance, missing usage, UTF-8 boundary and quota behavior only.
Rejected generations can still consume resources without a history entry.

### Reproduction

Use Python 3.12.13, the v1 development inputs already prepared as above,
and an isolated CPU runtime. The optional install and download require
network access. No application dependency or lockfile change. The runner
checks the model SHA-256 before loading. Keep captures, weights and output
local. The benchmark runner imports the current prompt builder, while
capture imports M4 application code and the unchanged v1 data loader.

```sh
root=$PWD
work=$(mktemp -d)
mkdir "$work/base"
git archive a48e88f src settings.py | tar -x -C "$work/base"
(cd "$work/base" && env -i HOME="$HOME" PATH="$PATH" \
  PYTHONPATH="$work/base/src:$work/base:$root" \
  PROVIDER_RATE_LIMIT_PER_MINUTE=10000 RUN_MODEL_BUDGET=100 \
  "$root/.venv/bin/python" -m benchmarks.capture_qa > "$work/base.jsonl")
CMAKE_ARGS="-DGGML_METAL=OFF -DGGML_NATIVE=OFF -DGGML_OPENMP=OFF" \
  CMAKE_BUILD_PARALLEL_LEVEL=4 uv pip install --python .venv/bin/python \
  --target "$work/cpu" --no-deps llama-cpp-python==0.3.16 diskcache==5.6.3
curl -fL -o "$work/model.gguf" \
  https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf
for mode in default structured selection metadata projection; do
  set --
  if [ "$mode" != default ]; then set -- "--$mode"; fi
  env -i HOME="$HOME" PATH="$PATH" PYTHONPATH="$work/cpu:$root/src:$root" \
    "$root/.venv/bin/python" -m benchmarks.inference_ablation \
    "$work/model.gguf" "$work/base.jsonl" "$@" > "$work/$mode.jsonl"
done
.venv/bin/python -m benchmarks.compare_development
make check
```

Each JSONL begins with 210 token and byte measurements followed by 48
generation records. For the input intervals use
`benchmarks.research.scoring.estimate` on (group, original tokens minus
metadata tokens) per source. For completion rates divide 1,000 by mean
elapsed milliseconds per arm.

### M5.4 • Regression gate

Three paired offline replays against the original tag used the final
application source (digest checked) and matching dependencies. All
174 scored development rankings and all four sets of retrieval metrics
matched M4 in every replay. No model was configured for these regressions.
All 120 synthetic Q&A requests per pass reported disabled. In each pass all
21 healthy candidate workflow runs completed with full section coverage
and 8/8 metric matches. All six injected timeouts failed explicitly and
five retained a partial report. There was one distinct candidate brief per
pass versus 20, 21 and 21 on the original. No speed claim from these
concurrent regression runs.

`make check` passed with 479 Python tests, 42 React tests, 90.48% replacement
line coverage and 76.56% branch coverage, including lint, formatting, type
checks and the production build. Six PostgreSQL/Redis and one Chroma test
skipped. No browser release validation, live financial providers, hosted
models or held-out scoring. The baseline tag and v1 benchmark files are
unchanged.

## Milestone 6 • 2026-12-30 • Locked evaluation and release decision

### M6.1 • Transfer beyond development

**Problem and hypothesis.** The development ranking comparisons all used
the same small sample. Would the observed default recall gains and faster
scope filtering transfer to untouched questions?

**Change and method.** No application changes. Lock candidate `2215a9b`
and reference `7c0f3e0`, verify v1 at `dde0531`, then call its original
indexing, retrieval, API, scoring, worker and SEC controls from a separate
runner. One fresh process per revision, original first. Keep raw outcomes
under ignored `data/runtime/research/final-v1/`. Use paired packet
bootstrap intervals. The one-shot command took 23.87 seconds. Inspection
of saved rows confirmed identical pair membership and reproduced the
stored summary after tightening the row-count assertion.

**Outcome and decision.** See the [complete comparison](research-results.md#reserved-evaluation).
Synthetic recall fell 3.125 percentage points despite a 4.86-point MRR
gain. Public recall changed by −1.67 points on FinQA, zero on TAT-QA and
+2.50 points on FinanceBench. All public recall intervals include zero.
Median search latency fell in all four samples. Warm full-workflow latency
increased from 87.68 to 92.97 ms. Both disabled arms achieved 0/48 numeric
answers and 9/32 abstentions. SEC probe agreement rose from 4/10 to 10/10.
Reject promotion and any claim of general retrieval improvement. Preserve
the candidate for audit and do not optimize on these results.

### M6.2 • Forecast controls and regression gate

**Problem and hypothesis.** The pipeline fixture worker cannot demonstrate
a forecasting advantage. Could simple drift or a line fitted to earlier
closes consistently outperform persistence on the authored controls?

**Method and outcome.** Use the existing three-session chronological
split on all seven valid price sequences. No new product path. Mean MAE
was 3.429 for persistence, 3.442 for drift and 2.721 for linear trend.
Terminal direction agreement was 2/7, 6/7 and 5/7 respectively. Do not
select a production predictor from these synthetic sequences. The separate
nine-case fixture run had zero unexpected failures. Real weights were
not exercised.

`make check` took 48.41 seconds. 481 Python and 42 React tests passed
with replacement line/branch coverage of 90.48%/76.56%. Seven optional
integration tests skipped. Formatting, lint, types and production build
passed. The separate forecast suite passed two tests and skipped the
real-weight test. See [reproduction and limitations](research-results.md#reproduce-and-inspect).
