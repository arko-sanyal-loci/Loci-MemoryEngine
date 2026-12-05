# Public memory evaluation: source and admission review

This is preparation for an independent public-data retrieval evaluation, **not a
new benchmark result**. No dataset payload, model weight, environment package,
judge service, private memory or GPU job was downloaded/executed for this stage.
Only bounded public metadata/cards and upstream README/license material were read.

## Primary sources and pins

The original [LongMemEval README](https://github.com/xiaowu0162/LongMemEval/blob/main/README.md)
describes a conversational-memory benchmark with500instances, full-history S/M
variants, an evidence-only oracle, session/turn evidence labels and abstention.
The upstream retrieval evaluation excludes abstention cases. The oracle lacks the
full distractor histories, so it cannot substitute for an S retrieval result.

The official cleaned dataset is pinned to Hugging Face revision
`98d7416c24c778c2fee6e6f3006e7a073259d48f`; its
[dataset card](https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned/blob/98d7416c24c778c2fee6e6f3006e7a073259d48f/README.md)
declares MIT licensing. The public tree reports:

| Artifact | Bytes | Intended use |
|---|---:|---|
| S cleaned |277383467|Candidate full-history retrieval evaluation |
| M cleaned |2737100077|Outside this initial small-resource scope |
| Oracle |15388478|Reader/evidence diagnostic only |

Exact file SHA256/LFS identifiers and metadata hashes are in source-pins.json.
These licenses are source declarations, not a legal determination of every
upstream filler source. No raw dataset is redistributed here. Preserve required
notices if later copying data. The GitHub commit metadata request failed, so
README Git blob SHAs from the connected GitHub tool are recorded rather than a
fabricated repository commit. This is a selected documentation/metadata review,
not a complete paper/code/data audit.

[LongMemEval-V2](https://github.com/xiaowu0162/LongMemEval-V2) is a distinct agent-
trajectory benchmark with different abilities, inputs and scoring. Its official
HF dataset metadata currently points to revision
`f152293e235517d504809563c833d7190b8c713b` and declares Apache-2.0. V2's documented
query boundary withholds gold/evaluator metadata from memory backends. Its default
reader/embedding/judge setup differs from this installed Nomic pipeline. V1 and
V2 scores must never be combined or presented as the same experiment. No upstream
installer, runner, external judge or model-download command was executed.

## Implemented preparation boundary

adapter.py converts a **supplied v1-shaped case**, producing separate retriever
input and evaluator-only grading views. The retriever receives exact source text,
roles and dates, plus opaque per-question/session/turn IDs. It never receives
question_type, answer, answer_session_ids, has_answer or raw benchmark IDs whose
prefix/suffix can expose labels. Mutating grading labels leaves retrieval input
unchanged. Repeated upstream session IDs in different questions map to separate
banks; dates remain source strings, with no invented timezone or real user.

This helper does not load/verify the dataset file, authenticate a user, infer
private-history ownership, persist an index or run retrieval. It explicitly reports
source_file_provenance_verified=False and private_user_authorization=False. Its
namespace hash prevents accidental evaluation-bank mixing, not an adversarial
privacy boundary or secret encryption. Whole prepared records must not be sent to
models: only retrieval_input is eligible; grading_key stays evaluator-only.

Strict unknown-field/type, duplicate-ID, aligned-array and resource checks fail
closed instead of silently skipping or truncating records. V2 schemas are rejected.
Fictional tests establish this contract; the actual pinned500records have **not**
been parsed or admitted, so compatibility with every real record is unverified.
No preparation count is a dataset accuracy score.

## Gates before inference

1. Acquire S into a new owner-private research-data directory under a bounded
   transfer policy; verify exact bytes, SHA256 and revision before parsing. Keep
   benchmark files separate from all user/workspace memory stores and backups.
   Never substitute oracle or M merely because they are easier to fetch.
2. Audit actual schema, dates, evidence-label consistency, duplicate content,
   question strata and per-case/turn/chunk sizes. Resolve unsupported data with a
   documented adapter revision, not an unnoticed skip. Public data may contain
   instruction-shaped text: treat every source as untrusted evidence.
3. Freeze a reproducible query-disjoint development/test selection before looking
   at test answers. Use question_type only for evaluator stratification, never as
   a retriever hint. Audit repeated history/evidence fingerprints across splits;
   disjoint question IDs alone do not establish independent data. Public benchmark
   exposure in model training is unknown; do not call it model-unseen or blind.
4. Build a complete-history bounded chunk/index path. Current stream plans cap
   points/sources and cannot silently represent every long history in one call.
   Never shrink the candidate pool to the evidence sessions, drop distractors,
   truncate qualifiers or hide over-capacity cases to improve MRR. Date strings
   with unspecified timezone require explicit evaluation semantics.
5. Measure candidate/chunk counts first, then freeze a small local inference budget
   and exact existing model/prefix/index pins. Preserve the earlier4-call/128-
   generation studies and failed gates; this is a separate future protocol. No new
   weights or paid fallback. Actual per-job/current GPU admission remains required.

## Proposed measurements, not executed results

Run lexical and pinned Nomic baselines against identical eligible full histories;
separate fixed/adaptive depth and report actual context cost. Evaluator-only gold
supports per-category MRR@k, any/all-evidence recall@k, evidence precision and
coverage. Abstention is evaluated separately, never assigned an artificial
reciprocal rank. Preserve per-case failures, truncation/overflow refusal and
confidence/coverage curves without treating cosine/heat as calibrated correctness.

The current 12-query probe is a known implementation fixture, not a tuning split
for this dataset. Calibrate optional gates on development data only and freeze them
before final test inference. No significance, generalization, answer accuracy or
8–10% compression-loss claim follows from the existing toy scores. External
model-judge commands shown upstream are not authorized defaults; begin with
deterministic retrieval metrics and plan separate reader/judge validation.

Focused validation:167 tests and67 subtests pass, including8new evaluation-adapter
cases and prior stream/CAL/canonical access/storage/semantic/manifest checks.
Push lint has no new errors (12 known unused warnings); diff check passes. Source
README snapshots were also matched to the connected GitHub blob SHAs; original
private capture copies remain preserved. No runtime engine or manifest changed.

## Complete-history planning preparation

`history_plan.py` adds an offline, label-free planning step after `retrieval_input`.
It validates the exact preparation schema, opaque IDs, roles, dates and original
resource bounds again. All sources and all turns are included, or the whole call
raises; there is no first-seven-facts selection, evidence-only pool or silent
capacity truncation. This is evaluation tooling, not a private-store interface.

Long turns split at Unicode codepoint boundaries under an explicit128–8192
content-UTF8-byte limit. Exact adjacent start/end offsets, original roles/dates
and content hashes support lossless reconstruction. Chunk IDs bind bank, source,
turn, offsets and exact content. No overlap, summarization, sentence relevance,
semantic independence, inferred timezone or ownership is asserted. Combining
marks or qualifiers may span chunks: context assembly must reconstruct appropriate
adjacent evidence before making an answer-quality claim.

The content byte bound excludes metadata, prefixes, serialization and the query.
It is **not** an embedding-model token bound or a provider request limit. The
plan explicitly reports token admission, source-file provenance and private
user authorization as unverified/false. No embedding or generation code is called;
a pinned tokenizer/context audit must account for the final rendered request.
Complete-bank capacity refusal is a reportable evaluation outcome, not permission
to drop records or switch to an oracle pool.

`source_ranking(plan, ranked_chunk_ids)` is an evaluator-only projection from a
trusted generated plan to first-occurrence unique-source order. Several retrieved
chunks from one session count once for session/source-level MRR; chunk/turn
metrics remain separate and must name their ranking unit and cutoff. Repeated or
foreign chunk IDs fail rather than being counted or silently skipped. No grading
answer, category, answer-session or answer-turn label enters the planner/ranker.
This helper does not itself calculate or publish an MRR or answer-accuracy score.

Six new fictional tests cover complete multilingual reconstruction, date/role
retention, lossless offsets, capacity refusal, label-change invariance, stable
content-bound IDs, per-question isolation, strict schema and source-rank behavior.
Together with the existing adapter checks:14 tests and23 subtests pass. These do
not admit the actual500-case payload or replace split/overlap, real tokenizer,
index-capacity, inference-budget or held-out quality gates above.
