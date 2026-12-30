# Financial AI Agent • Final technical report

30 December 2026 · [Experiment log](research-experiments.md) ·
[Evaluation contract](research-evaluation.md) · [Architecture diagram](../README.md#architecture)

**Decision — keep the candidate in development.** Source verification and
scoped search improved, but the reserved synthetic sample exposed a recall
loss. The model-disabled system cannot answer numeric questions. Neither
the CPU experiment nor the fixture tests establish reliable live answers.
The application remains locked at `2215a9b`. No post-evaluation tuning,
release, deployment or legacy retirement took place.

## What changed and why

The reference `7c0f3e0` already contained FastAPI, React, durable jobs,
an extractive Q&A path and a separate legacy stack. The measurements
compare the primary application at two revisions. They do not compare
Flask to FastAPI. The legacy CLI was restricted to grounded historical
reporting. Legacy code remains pending [parity checks](replacement-workflow.md).

1. **Freeze before changing behavior.** The small regression examples
   saturated retrieval. M1 pinned the original Git tree and lockfile,
   defined independent fictional questions plus public retrieval subsets,
   and froze groups, scoring and inclusion rules at `dde0531`.
2. **Verify claims before publication.** M2 expanded SEC parsing and
   mapped annual inputs by reporting period and availability. A parser-only
   change matched 8/10 synthetic targets, a mapper-only change 6/10, both
   together 10/10 versus 4/10 originally. The worker verifies stored inputs
   and recomputes values. FastAPI and React expose the filing details.
   Mutating one field or artifact at a time blocked 7/7 publications versus
   1/7 originally. This guards against inconsistent records, but shared
   formula errors and inaccurate upstream inputs can survive.
3. **Restrict the search before ranking.** M3 moved run, ticker and time
   eligibility into SQLite, then added term coverage to BM25. Against M2,
   with one eligible passage and 10,000 unrelated matches, median query
   time across three trials fell from 34–38 ms to 0.25–0.27 ms. The paired
   mean saving was 35.14 ms [33.71, 37.89]. With no distractors it cost
   0.027 ms extra. Different chunk sizes did not improve development recall.
   Chat exposes passage-only search, period filters and optional local
   hybrid retrieval. See the [retrieval study](research-experiments.md#m32--which-ranking-changes-help).
4. **Route expensive work.** M4 pins a conservative scope before collection.
   The worker overlaps independent news and SEC I/O where supported and
   shares normalized evidence across analysis stages. Unknown requests
   retain full scope. React shows the plan. Short synthetic requests
   benefited, but just 1/90 public development questions narrowed.
5. **Bound the prompt.** M5 preserves full excerpts and original chunk IDs
   while keeping repeated citation metadata server-side. A configurable
   UTF-8 guard stops oversized requests before dispatch. React shows
   provider-reported usage when available. Rejected generations may still
   consume resources. No weaker validation was accepted to raise answer rates.
6. **Evaluate once.** M6 archived both revisions and the v1 harness in
   fresh directories, verified the split fingerprints and dependency lock,
   and ran the held split once per arm. All evaluation code is external
   to the locked product. A subsequent row-count assertion was checked
   against saved outputs without invoking retrieval again.

## Reserved evaluation

The 140 cases consist of 80 synthetic and 60 public examples. The 32
unanswerable synthetic questions have no retrieval target. All 879 packet
records were accepted in each arm (96, 657, 100, 26 respectively).
The first three distinct evidence records from up to twelve passages count.
Values below are original → candidate. Δ intervals are paired 95% percentile
bootstrap intervals over groups, 1,000 draws, seed 1729.

| Source | Ranked / groups | Precision@3 | Recall@3 | MRR@3 | nDCG@3 |
|---|---:|---:|---:|---:|---:|
| Synthetic | 48 / 8 | .500 → .479 | 1.000 → .969 | .920 → .969 | .927 → .958 |
| FinQA | 20 / 10 | .417 → .400 | .692 → .675 | .692 → .708 | .678 → .674 |
| TAT-QA paragraphs | 20 / 20 | .333 → .333 | .950 → .950 | .925 → .925 | .932 → .932 |
| FinanceBench enriched pages | 20 / 4 | .233 → .250 | .567 → .592 | .492 → .483 | .496 → .491 |

| Source | Δ precision interval | Δ recall interval | Δ MRR interval | Δ nDCG interval |
|---|---:|---:|---:|---:|
| Synthetic | [−.042, −.007] | [−.063, −.010] | [.017, .080] | [.011, .053] |
| FinQA | [−.033, 0] | [−.033, 0] | [−.016, .107] | [−.028, .045] |
| TAT-QA paragraphs | [0, 0] | [0, 0] | [0, 0] | [0, 0] |
| FinanceBench enriched pages | [0, .067] | [0, .100] | [−.056, .089] | [−.041, .069] |

The candidate moved some first hits earlier while missing more required
support on synthetic questions. Better first-hit rank cannot guarantee
complete evidence for a calculation. Every public interval includes zero.
The development recall gains across all four sets did not generalize.
The paired comparison measures the complete default path and cannot isolate
the cause of a particular loss. Treat the synthetic regression as unresolved.
Any later ranking experiment needs development data and a fresh untouched
test set for confirmation. Do not reuse v1 for model selection.

FinQA uses rows and sentences, TAT-QA uses a paragraph subset and FinanceBench
pools annotated pages within companies. Only four FinanceBench issuers
contributed to the reserved sample. These tasks have different retrieval
pools and are unsuitable for an aggregate leaderboard score. The split is
procedural, with possible issuer overlap across TAT-QA and other sources.
See [dataset credits and construction](research-evaluation.md#corpus-and-split).

### Answer availability and operational behavior

Both arms returned 71 disabled and nine insufficient-evidence responses.
Numeric success and fully grounded success were 0/48, citation coverage
zero and precision undefined. Correct abstentions were 9/32. Neither arm
called a model or incurred inference charges. Token counts are unavailable.
The results measure the default service with providers disabled.

| Offline operation | Median ms | p95 ms | Serial operations/s |
|---|---:|---:|---:|
| Synthetic search | .399 → .370 | .619 → .510 | 2323 → 2550 |
| FinQA search | 1.525 → .634 | 2.738 → .801 | 619 → 1615 |
| TAT-QA search | .507 → .401 | .686 → .510 | 2165 → 2496 |
| FinanceBench search | 1.506 → 1.014 | 3.053 → 1.387 | 539 → 964 |
| Synthetic FastAPI Q&A | 4.802 → 5.314 | 5.630 → 5.871 | 207 → 177 |
| Full warm synthetic workflow | 87.68 → 92.97 | 96.66 → 98.66 | 11.26 → 10.80 |

The original ran first. Treat these timings as descriptive. No network,
transport or concurrent user load was included. Each separate full-workflow
control ran one cold job (6.68 → 6.50 seconds with fresh font caches)
and 20 warm jobs. Within-process median intervals were [86.10, 89.65]
and [89.74, 94.06] ms. Full jobs were slower, consistent with the earlier
[paired verification experiment](research-experiments.md#m23--repeatability-and-measured-overhead).
Both arms completed all 21 healthy jobs with eight expected sections and
8/8 snapshot values per job. Ordered brief hashes fell from 21 distinct
to one. All six injected single-lane timeouts failed explicitly in each
arm. Five retained partial reports, with no report for quote failure.
The separate SEC control reproduced 10/20 → 20/20 normalized observations
and 4/10 → 10/10 matching calculations. This is synthetic parser coverage,
not an audit of live filings.

## Controlled development experiments

These studies used development questions or separate controls. They explain
the engineering decisions and do not add observations to the holdout.

| Question | Controlled result | Decision |
|---|---|---|
| Does vector search consistently improve ranking? | FinQA recall@3 was .617 for BM25, .500 for local LSA, .583 for reciprocal rank fusion and .667 with fusion plus term coverage. On synthetic data the last method scored .905, equal to lexical plus coverage, with lower MRR. | Keep hybrid optional for 2–512 scoped passages. Use lexical fallback. Dense LSA is a local linear projection. No pretrained neural retrieval claim. |
| Do more analysts improve the same facts? | Single, serial specialists, threaded specialists and routed specialists all passed 2,400/2,400 deterministic claim checks. Median dispatch times were 5.21, 7.29, 24.75 and 5.38 µs. | Reject threading for cheap calculations. This measures structured evidence handling only. Live multi-agent reasoning remains unverified. |
| Does routing or I/O overlap help? | In 48 jobs per arm, full serial, full with overlap, routed serial and routed with overlap had medians of 185.34, 140.26, 86.88 and 91.68 ms. All matched 224/224 requested sections. | Keep bounded overlap for eligible collectors. With routing, adding overlap worsened median latency but reduced p95 from 185.80 to 142.11 ms. |
| Can less context preserve the evidence? | For the Qwen tokenizer, mean input fell by 60.0% synthetic, 55.5% FinQA, 50.5% TAT-QA and 45.9% FinanceBench over 210 prompts. | Retain full passages and stable chunk IDs. Do not silently truncate or substitute ID-only output. |

The routing study used six short requests, eight rotated blocks and
simulated waits of 20 ms per SEC lane and 35 ms for news. Full serial
versus routed overlap saved a paired mean 100.30 ms [95.06, 103.97]
and reduced collector invocations from 288 to 184. These are neither
HTTP request counts nor production response times. The complete worker
control above uses full jobs without those injected waits.

### Actual CPU generation

Five comparisons used 12 unique development questions each, two arms
and two passes for 240 generations with Qwen2.5-0.5B-Instruct Q4_K_M,
four CPU threads and 192 output tokens versus the application's 1,500.
The direct comparison held evidence, model and budget fixed. Median time
per attempt fell from 3.70 to 2.80 seconds. Mean generated tokens increased
from 47 to 98 and ceiling hits increased from 0 to 10 of 24.
**Both arms failed all 24 validations**, split evenly between synthetic
and public questions. There is no measured improvement in valid-answer
latency or reasoning. Quote grammar yielded only one distinct accepted
question on the projected input, with an irrelevant citation alongside a
relevant one. Both ID-only alternatives selected evidence on every repeated
unanswerable trial. Those alternatives remain outside the app.
[Model pin, ablations and commands](research-experiments.md#m52--can-a-small-cpu-model-return-usable-citations)

### Separate chronological forecast controls

The forecasting implementation and authored prices are unchanged across
revisions. Withhold the final three sessions of each valid synthetic
fixture. Fit only the preceding eight sessions (two in the short case).
Use the fixture's constant split-adjusted series directly. The snapshot
contains only earlier prices and the known forecast calendar. Exclude
the two predeclared invalid inputs. Average the seven case-level metrics
equally. Price errors use synthetic USD units.

| Baseline | Mean MAE | Mean per-case RMSE | Terminal direction matches |
|---|---:|---:|---:|
| Last price | 3.429 | 3.875 | 2/7 |
| Drift | 3.442 | 4.020 | 6/7 |
| Linear trend | 2.721 | 2.806 | 5/7 |

Seven authored sequences cannot establish market performance. The separate
Kronos fixture suite exercised nine paths, including invalid inputs, with
zero unexpected failures. Its stub provides no evidence about trained
weights. Real Kronos weights, historical point-in-time feeds, complete
corporate actions, a matched live analyst comparison and scaled-service
validation were outside this run. No forecast was promoted.

## Reproduce and inspect

Use the [supported runtimes](development-runtimes.md) with the original
commits available locally. No paid services, live market calls or GPU are
needed. The public inputs require a one-time network download. Model
experiments use the separate pinned CPU installation in the experiment log.

```sh
uv sync --locked --all-groups
.venv/bin/python -m benchmarks.research.fetch
.venv/bin/python -m benchmarks.research.check_split
.venv/bin/python -m benchmarks.compare_development
.venv/bin/python -m benchmarks.forecast_controls
make kronos-benchmark
make check
```

For an independent reproduction in a fresh checkout, run
`.venv/bin/python -m benchmarks.final_evaluation` once. It exports
both locked revisions and the M1 harness, checks the manifest, uses
isolated model-disabled settings and refuses to replace prior results.
The original v1 development command remains unchanged. On this machine
inspect the existing ignored `data/runtime/research/final-v1/` directory.
It contains `manifest.json`, the per-arm `original.json` and `candidate.json`
and paired deltas in `summary.json`. Preserve these files. New experiments
must not use this split for tuning. See the [experiment log](research-experiments.md)
for scripts, seeds, timing intervals and rejected alternatives.

The final paired command took **23.87 s** including split checks and
exports. The final `make check` took **48.41 s** on this workstation.
481 Python and 42 React tests passed. Replacement coverage was 90.48%
lines and 76.56% branches. Six PostgreSQL/Redis tests and one Chroma test
skipped. The additional Kronos suite passed two tests and skipped real
weights. Lint, format, type checks and the production build passed.
Browser release validation remains outstanding.

## Résumé bullets

- Built evidence verification for a FastAPI and React research application, increasing SEC-style fixture agreement from 4/10 to 10/10 calculations and blocking all seven tested publication inconsistencies.
- Scoped SQLite full-text retrieval by research run and evidence availability, reducing median lookup time from 34–38 ms to 0.25–0.27 ms with 10,000 unrelated passages in a controlled benchmark.
- Implemented question-directed workflows and bounded I/O overlap, reducing collector calls by 36% while matching 224/224 requested report sections in a synthetic workload.
