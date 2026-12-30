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
