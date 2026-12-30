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
