# Offline retrieval and compression metric contract

This is a new deterministic, synthetic, **offline fixture harness**, not a rerun
of the frozen four-call or 128-generation studies. No model, embedding, GPU,
network, private corpus, ingestion or live database is used. Production admission
is always false. The authored rankings intentionally demonstrate that a higher
MRR can coexist with losing exact answer evidence after compression.

## Reproduce

From the repository root, with standard Python (no dependency install):

```sh
python -B research/offline_quality/20261205/evaluate.py \
  research/offline_quality/20261205/fixture.json --output /tmp/new-offline-quality-result.json
python -B -m unittest discover -s tests -p test_offline_quality_harness.py
```

The JSON output path must not already exist. Omitting `--output` prints JSON.
The fixture and evaluator SHA256s are in `results.json`. The CLI caps fixture
reads at 256KiB, rejects duplicate JSON keys/nonfinite constants and enforces
bounded schemas. Each scored ranking must have unique document IDs and exact
query coverage; score ties use document-ID ascending order. Zero, boolean,
fractional or oversized cutoffs are rejected. No random or model sampling occurs.

The repository's existing `loci_engine.tau_gate.reciprocal_rank/evaluate_mrr`
remain untouched: they score empty-qrel abstention as reciprocal rank1 and use
NaN for empty subsets. This research interface deliberately keeps that different
convention separate, reporting no-positive-judgment queries outside the MRR
mean and JSON null when the relevant-query denominator is zero. No legacy target
or production quality gate is inherited or overwritten.

## Metrics and denominator

- MRR@3 uses the first document with qrel grade >0; misses and relevant-query
  abstentions score0. Denominator: 3 positive-qrel queries, not all4 queries.
- Recall@3 counts all grade>0 documents. Graded NDCG@3 uses gains `2^grade-1`;
  grade3 direct answers outrank grade1 contextual information in ideal DCG.
  These supplementary metrics make context/direct-answer distinctions visible.
- The fourth query has no relevant document by fixture construction. Its
  retrieval abstention is counted separately. For real incomplete qrels, absence
  of a positive judgment would not prove the query unanswerable.
- Compression greedily keeps complete ranked documents if the exact rendered
  context fits a15-token **synthetic whitespace** budget; citation IDs count.
  It never sees qrels, expected answers or evidence labels. Oversized documents
  are skipped, not partially truncated. This is a lossy demonstration packer,
  **not the production compressor or a proposed rollout**.
- Exact evidence retention requires the designated document ID and literal
  evidence fragment to remain. Full-input and packed evidence counts are kept
  separate so an upstream retrieval miss cannot be hidden as compression loss.
- Answer checks extract a literal `field=value;` from retained context. They
  are fixture-only deterministic exact matches, not LLM answer accuracy. The
  unanswerable fixture's null answer is included in the4-case answer denominator;
  retrieval abstention and answer abstention are not conflated.

## Measured fixture output

| Authored ranking run | MRR@3 | NDCG@3 | Recall@3 | Retrieval abstentions (all / no-positive) |
|---|---:|---:|---:|---:|
| Baseline | 0.500000 | 0.548096 | 0.666667 | 2 / 1 |
| Candidate | 0.833333 | 0.643482 | 1.000000 | 0 / 0 |

| Same whole-document packer | Input → packed whitespace tokens | Savings | Required exact evidence full → packed (3 total) | Fixture answer matches full → packed (4 total) |
|---|---:|---:|---:|---:|
| Baseline ranking | 73 → 23 | 68.49% | 2 → 1 | 3 → 2 |
| Candidate ranking | 107 → 52 | 51.40% | 3 → 0 | 4 → 1 |

The candidate's first relevant items are contextual documents for two queries;
MRR treats them as relevant while the packer omits the direct-answer document.
The fixture **fails evidence/answer preservation** despite higher MRR. Savings
are not model tokens, credit savings, semantic quality or an8–10% quality bound.
The labels/rankings were authored as a metric counterexample, not independently
collected measurements of a retrieval algorithm. These four exposed fixtures
provide arithmetic and failure-mode checks, not statistical generalization.

Tests cover hand-calculated rank/cutoff/graded gain, empty/no-positive/missing
queries, duplicate query/ranked/evidence IDs, deterministic ties, strict numeric
boundaries, whole-fact packing, immutable inputs, gold-independent selection,
unknown documents, preserved failure evidence, strict JSON and output refusal.
No quality claim about actual LOCI retrieval, a user database, a model or the
production compressor follows. A later adapter must supply a frozen judged corpus,
exact scoped source/citation bindings, real tokenizer, model/answer rubric and
held-out evaluation; none is activated here.
