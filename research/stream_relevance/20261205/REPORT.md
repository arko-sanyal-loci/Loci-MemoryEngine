# Stream relevance extraction and local inference A/B — 5 December 2026

This is a **known-case fictional engineering probe**, not a blind study, private
corpus migration, clinical/QOL validation or production release. All20source
sentences,12queries, relevance labels, anchors, parameters and source hashes were
frozen before local inference.11queries have labelled evidence and one does not.
No weights, thresholds or fixture cases were changed after seeing results.

## What is connected in source

Completed-stream canonical rows can be integrity-checked and decoded into exact
sentence/line excerpts with record/revision/hash and character offsets. Email,
decimal and Unicode preservation has regressions. Two trusted admitted source
loaders (memory and documents) execute concurrently and fuse into one same-scope,
current-revision pool; partial failures refuse release. No new retrieval database.
Thread cancellation cannot kill already running callbacks; actual providers must
honor their own deadline and the host must bound concurrent requests.

Nomic-compatible, pinned same-space vectors score query relevance and category
anchor similarity. Heat equals nonnegative query cosine as an **experimental
staging recommendation**; canonical heat.tier supplies logical hot/mild/cold
labels. No device allocation occurs. Heat is not evidence reliability, calibrated
confidence or permission. Five category hypotheses cover QOL, memory, contacts,
work and documents. Date/category span counts are observations, not emotion,
personality, quality-of-life or work-hour diagnoses. These categories are not the
same as CARD's four query archetypes. CARD supplies the query archetype/base depth;
this optional wrapper caps depth at7, covering requested category hypotheses before
filling by relevance. Caller-selected categories are task hints, never gold labels.

Literal selected quotes can become CAL source_quote candidates. The actual CAL
router independently rereads current canonical citations and its own purpose
permits, handles conflicts/lineage/harm and requires human review for unknown harm.
A narrow JSON-decoding fallback supports exact escaped Unicode/quotes in admitted
stream sources; paraphrase and stale revisions still fail. No automatic learning,
contact creation, person labels, emotion inference, policy changes or fact
promotion. Critical thinking here is review questions and CAL evidence/alternative/
falsification boundaries, not a measured autonomous reasoning improvement.

## Measured retrieval

| Arm | MRR at selected depth | Macro evidence recall | Mean context bytes |
|---|---:|---:|---:|
| Lexical, fixed depth |0.7273|0.8182|377.4|
| Nomic, fixed depth |1.0000|1.0000|918.1|
| Nomic, adaptive depth |1.0000|1.0000|947.2|

MRR averages reciprocal rank of the first labelled relevant **selected** excerpt
on11answerable queries; recall counts all required labelled evidence, including
three separate sources in the multi-category case. The unanswerable query is
excluded from MRR/recall and reported separately. Same candidate pool and4096-byte
ceiling across arms; adaptive depth may use more slots/bytes. This is not a
matched-context-cost claim. The fixture is small, authored by the implementer and
already known; perfect observed scores must not be generalized. No significance,
confidence interval, hidden holdout, compression-quality or benchmark-suite-wide
gain is established. Selection never reads qrels; gold is consulted after ranking.

Local NVIDIA Nomic embed-text:v1.5 completed one37-text batch (20source excerpts,
12queries,5anchors),768dimensions, in1.710seconds HTTP time. Immediate Ollama
residency reports the full model size in VRAM. No model downloads or new weights.
Shared batched indexing time is not per-query end-to-end latency. On Cloud CPU,
5balanced arm-order repetitions of12queries gave median ranking times0.634ms
lexical,84.024ms Nomic-fixed and82.847ms adaptive; p95 values1.771/101.519/107.181ms.
Python repeatedly normalizes vectors/anchors: this is a measured cost, not a speed
win from semantic retrieval. Provider concurrency was verified with a barrier
unit test; live document-search or parallel speedup was not measured.

## Diagnostic output pair

The same pinned local7B model received the same multi-part question, fixed seed20261205, temperature0
settings,4096context and160prediction cap. Both contexts included all required
sources. Lexical response: deadline12December, contactemail, backup/rollback.
Adaptive response: same facts plus contact nameMira and a structured name/email
object. Outputs are preserved verbatim. This is one pair, not answer-quality
statistics. JSON contact schema differed, so a production consumer needs a strict
schema and unsupported-field validation. This inspection is post-hoc, not a
preregistered five-field success score.

Generation HTTP times were2.748s then0.857s, with35/56generated tokens. The first
call includes a cold model load and the second reuses a warm model; **no generation
speedup can be attributed to the new retrieval method**. Both are diagnostic
counterfactuals only. The lexical retrieval gate failed, so a live system must not
use that diagnostic response as an admitted answer. Request count: one embedding
batch plus two generations; no retry, frozen historical study rerun or private data.

## Weakest links and what went wrong

1. Adaptive depth produced **zero extra MRR/recall** here while returning3.2%more
   bytes than Nomic-fixed. Defaulting to deeper context is not justified by this
   result. More difficult held-out multi-source cases are needed.
2. The care paraphrase found the right evidence but failed the experimental0.70
   score gate. The paid-hours question found the right evidence but failed the0.04
   margin gate. Nomic arms admitted9/11answerable queries and rejected the one
   no-answer query. One negative cannot validate abstention. Lexical/cosine scales
   are different, so their shared numeric gates are not comparable calibration.
3. Single-anchor category assignment is coarse: the equipment-budget excerpt
   was assigned documents, not work. Categories may overlap; independently
   labelled multilingual/multi-category data are needed before changing routing.
4. Sentence splitting is a bounded heuristic, not semantic extraction. It can
   miss abbreviations, unusual punctuation, multilingual boundaries or qualifiers.
   QOL time trends need reference periods and user-stated interpretation; contacts
   need exact identity/consent validation. No inferred personal ownership.
5. Relevance cannot establish entailment, facts, independence of repeated sources,
   serious-harm absence, consent or confidence. Explicit conflict metadata is
   tested, but automatic contradiction detection was not benchmarked here.
6. The local model's output schema varies. Strict schemas, citation/entailment
   checks and independently judged answers are needed before live output.
7. Actual current OAuth/purpose admission, provider wiring and a global local-GPU
   broker remain production gates. This module is an optional planner over already
   admitted sources; equality labels and fixture flags do not authenticate anyone.

Next experiment: an independently labelled held-out corpus with adversarial
conflicts, hard negatives, ambiguous ownership, multilingual contacts and changing
QOL context; preserve the raw sources, evaluate per-category MRR/recall/precision,
selective accuracy/coverage, calibrated abstention and equal-cost latency. Only
then test alternative depths and cached vector normalization on a separate tuning
partition. Keep any learned parameters outside the final test partition.

## Subsequent performance-only stage

The original source hashes and measurements above refer to PR41 commit402b808b,
before request-local vector preparation. Historical source files are retained in
`research/stream_vector_preparation/20261205/baseline_*.py` and Git. The subsequent
matched measurement and exact-output checks are separate evidence, documented in
that directory; original model calls, vectors, thresholds and scores are unchanged.
