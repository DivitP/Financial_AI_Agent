# Research evaluation protocol v1

The reference is Git commit `7c0f3e00bbf8f132f514cd8bfb9557baaad8df97`
(tree `d4398d043bf5667ad06a1ff40c8581d416c5ad62`, local tag
`research-baseline-v1`). Use the full commit even if the tag is unavailable.
Only the external measurement harness was added in milestone 1. See the
[experiment log](research-experiments.md) for measured results.

## Reproduce the baseline

Use a checkout with that commit in its history and the [supported runtimes](development-runtimes.md).
Use the original Python environment for matched comparisons. The original
uv.lock SHA-256 is `2cceed19f0b9448db030a0bbaa420a4aa3cc0b75a62f6d027009ce22e45e0e5f`.
The runner uses the calling Python environment. If dependencies change later,
install the original lock in a separate environment and use that interpreter.

```sh
uv sync --locked --all-groups
# Once, requires network access to GitHub only
.venv/bin/python -m benchmarks.research.fetch
# Remaining commands are offline
.venv/bin/python -m benchmarks.research.check_split
for repeat in 1 2 3; do
  .venv/bin/python -m benchmarks.research.run || break
done
```

The downloader verifies three pinned source hashes before saving local data.
Keep the downloads under ignored `data/runtime/research/public/`. No third-party
dataset content is vendored. The offline runner verifies the frozen files, exports
the original Git tree to a fresh temporary directory, isolates settings from
the developer's environment and checks the actual application import paths.
Each execution writes a new ignored `data/runtime/research/baseline-*.json`.
These contain individual rankings, failure states, durations and aggregate
statistics. Preserve those files locally. No model, provider account, database
service or GPU is required. API rate limits are raised only inside the benchmark.

Run the additional SEC and index-size probes against the original implementation
from the repository root with the same interpreter and a disposable directory.

```sh
scratch=$(mktemp -d)
git archive 7c0f3e00bbf8f132f514cd8bfb9557baaad8df97 | tar -xf - -C "$scratch"
cp -R benchmarks/research "$scratch/audit_v1"
python_bin="$PWD/.venv/bin/python"
(cd "$scratch" && PYTHONPATH="$scratch/src" "$python_bin" -m audit_v1.probes)
```

## Corpus and split

| Source | Development | Reserved | Relevance unit |
|---|---:|---:|---|
| Independent synthetic | 120 | 80 | One or more invented fact records, or abstain |
| [FinQA, Chen et al.](https://github.com/czyssrs/FinQA) | 30 | 20 | Annotated table rows and sentences |
| [TAT-QA, Zhu et al.](https://github.com/NExTplusplus/TAT-QA) | 30 | 20 | Supporting paragraphs |
| [FinanceBench, Patronus AI](https://github.com/patronus-ai/financebench) | 30 | 20 | Supporting filing pages |

These are local retrieval tasks derived from public examples. They have different
candidate pools, cutoffs and metrics from the official leaderboards. Preserve upstream
attributions and review upstream terms before redistributing data. TAT-QA identifies
its dataset as [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The adapters select subsets, serialize tables and pool pages as described below.

- FinQA uses the first eligible question per page from dev.json, concatenates
  pre/post sentences and prepends headers to table rows. The gold indices must
  refer to present records. Programs and answers are withheld from retrieval.
- TAT-QA uses the first text-only question with paragraph annotations per
  eligible development context. The flattened table is a distractor. This
  subset does not measure hybrid table reasoning.
- FinanceBench uses the open JSONL edition. It pools full annotated pages by
  company, retaining questions with at least one other candidate page.
  These small, enriched pools do not simulate searching entire filings.
- Each public sample takes the first eligible cases in upstream order after
  grouping. SHA-256 of the group key modulo five assigns residues 0 and 1
  to the reserved split. FinQA and FinanceBench use issuer keys with explicit
  ticker aliases. TAT-QA uses table UUIDs because reliable issuer IDs are
  unavailable. Cross-source issuer isolation cannot be guaranteed for TAT-QA.
- Synthetic data uses 20 fictional issuer packets with ten questions each.
  The development split has 24 factual, 24 calculation, 24 historical, 18
  ambiguous, 18 edge and 12 revision cases. The reserved split has 16, 16,
  16, 12, 12 and 8 respectively. Distinct templates, issuers and years
  reduce overlap. Repeated templates within a split limit effective sample size.

`freeze.json` binds the code for selection, scoring and baseline execution.
`splits.json` binds complete selected packets including questions, labels and
documents. `check_split` checks both partitions for shared case IDs, group keys,
trimmed lowercased question strings and identical documents over 100 characters.
It performs no retrieval or answer evaluation. The reserved set is visible
to maintainers and could have appeared in model pretraining. This is a
procedural holdout, without a claim of blind third-party evaluation.

Use development only until all choices are fixed. The runner has no held-out
execution flag. In milestone 6, lock the candidate revision and run the same
scorers on both revisions once on the reserved split. Publish all outcomes,
including failures. Do not update v1 goldens, tolerances or inclusion rules
after seeing outcomes. A later protocol requires a separate version and
a new untouched test set.

## Scoring contract

1. Index each packet in an isolated research run. Use deterministic UUIDs,
   placeholder record URLs and a common 2026-01-01 UTC timestamp to isolate
   textual retrieval. Dates inside synthetic questions test period selection,
   not point-in-time market availability. Rejected documents stay in the denominator.
2. Ask the primary ResearchIndex for 12 passages per answerable question and
   retain the first three distinct evidence records in order. Precision divides
   hits by three even for shorter lists. Recall divides by all labelled sources.
   MRR uses first hit through rank three. nDCG uses binary gains, log2(rank+1)
   discount and the ideal top three. Average by question, separately by source.
3. Send all independent synthetic questions through the real FastAPI Q&A endpoint.
   Require status answered, numeric value within 0.005 absolute of the gold in the
   requested unit and exact unit equality. A grounded success additionally requires
   every required record and no incorrect ID/URL pairs. Citation coverage is recall
   over required records. Citation precision is undefined without citations.
   Unanswerable cases require insufficient_evidence with no number or citation.
   Disabled status never earns abstention credit. No scripted model supplies answers.
   The baseline excerpt schema has no structured numeric field. Its disabled path
   measures availability only. Any future adapter must extract actual application
   output without access to labels.
4. Use one cold and 20 subsequent runs per process for the separate synthetic
   worker test. Measure API creation through explicit local processing to latest
   report GET. Include chart generation and persistence. Exclude server transport,
   polling and external I/O. Count eight expected sections, exact agreement with
   eight independent snapshot targets and distinct ordered brief hashes. Inject
   one timeout in each source lane separately. Report failures and report presence.
5. Report 95% percentile intervals from 1,000 cluster bootstrap draws (seed 1729),
   by issuer or TAT-QA context for quality and by individual request for within-run
   median timing. p95 uses nearest rank. Serial throughput is reciprocal mean
   latency. No concurrency or live throughput claim follows. For future comparisons
   pair cases before resampling, hold model revision, input evidence, prompt budget,
   retries and hardware constant, alternate execution order and report paired deltas.
   Separate model-disabled, local-model and live evaluations. Record unavailable
   token counts as missing. Never infer model quality from fixture responses.
