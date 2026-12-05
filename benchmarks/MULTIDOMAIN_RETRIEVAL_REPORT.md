# Controlled Multi-Domain Retrieval Curve

Status: deterministic synthetic diagnostic; not a production-corpus claim

## Protocol

Three frozen suites were split into calibration and held-out halves:

1. clean single-fact retrieval;
2. cross-domain and multi-document retrieval;
3. unsupported/adversarial queries that should abstain.

The grid contains 605 configurations over lexical weight, retrieval depth, and
absolute admission threshold. Configuration selection used calibration rows
only. Held-out rows were opened after selection. Ranking is deterministic and
does not mutate heat, call a model, or depend on query order.

## Selected calibration point

- lexical weight: 0.2 (character-gram semantic proxy: 0.8)
- top-k depth: 2
- absolute admission threshold: 0.3
- calibration MRR: 0.8889
- calibration recall: 0.8333
- calibration adversarial abstention: 1.0000

## Held-out result

- MRR: 0.7778
- expected-document recall: 0.7222
- complete evidence-set retrieval: 0.6667
- adversarial abstention: 1.0000

All three clean held-out lookups succeeded. All three unsupported held-out
queries abstained. All remaining failures were multi-document retrieval:

- `m2`: the direct-hedge companion was ranked second but fell below the
  admission threshold;
- `m4`: both correct security documents occupied ranks 1–2, but both fell
  below the threshold;
- `m6`: semantic mismatch put `sec_lateral` first; the margin document ranked
  second and the direct-hedge companion was outside top 2.

## Root causes exposed

1. A single global threshold conflicts with multi-hop recall. It correctly
   rejects unsupported questions but also suppresses weak-yet-complementary
   evidence.
2. A single-vector query cannot reliably express both hops of an implicit
   relation. Query decomposition or graph expansion is needed for `m6`.
3. Per-query min/max normalization is invalid for abstention because it forces
   every query's best candidate to score 1.0. The harness retains absolute
   evidence strength instead.
4. The production engine's fixed equal RRF weighting and fixed `RRF_K=60`
   cannot be evaluated by this proxy alone; a second phase must replay these
   same frozen cases through the actual embedding model and sqlite-vec store.
5. Production retrieval reinforces heat on every returned chunk. Benchmarks
   must use a fresh database snapshot or disable reinforcement to remain
   order-independent.

## Next experimental configuration

Keep the selected first-hop configuration, then add a second bounded retrieval
only for relational/multi-session queries:

- decompose the query into two evidence obligations;
- retrieve top 2 independently for each obligation;
- union and rerank the candidates;
- admit a companion document using pair coverage, rather than requiring both
  documents to clear the single-document threshold;
- retain the strict absolute threshold for unsupported single-hop queries.

This is a diagnosis and experimental recommendation, not yet a production
configuration change.
