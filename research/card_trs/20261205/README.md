# Paired CARD-depth / TRS tie diagnostic

New **offline exposed synthetic** evaluation. No sealed Monte Carlo/stress code,
old four-call/128-generation study, private data, model, network or database is
run by `evaluate.py`. Original research modules remain unchanged.

Frozen fixture:18 fictional documents,8 queries. `embedding-inputs.json` contains
exactly26 prefixed strings for an independently controlled external embedding
producer. Four preselected generation cases are `multi`, `equilibrium`,
`contradiction`, `noanswer`; adaptive TRS-off/on yields exactly8 contexts. Root
controls any actual model producer separately; a file or context export is not
an authorization to run it. Corpus/qrels/thresholds must not be tuned after its
outputs. Authored vector results are not Nomic results.

```sh
# Pure CPU synthetic vectors; new paths required:
python -B research/card_trs/20261205/evaluate.py --output /tmp/new-card-trs.json \
  --contexts /tmp/new-card-trs-contexts.json
# Same frozen fixture, externally pinned embeddings; no requests in this command:
python -B research/card_trs/20261205/evaluate.py --vectors /private/fixed-vectors.json \
  --output /private/new-nomic-result.json --contexts /private/new-contexts.json
```

External JSON exact schema: `format: loci.card-trs-vectors.v1`,
`fixture_sha256`, `model:{tag,digest,dimensions,query_prefix,document_prefix}`,
`documents:{exact_doc_id:[finite numbers...]}`,
`queries:{exact_query_id:[finite numbers...]}`. Exact ID coverage, prefix/digest,
finite bounded nonzero equal dimensions are mandatory, dimension768 supported.
The CLI verifies raw fixture hash against protocol. Metadata asserts provenance;
it is not an authenticated producer receipt or model-execution verifier.

## Factorial interventions

All four arms share the **same eligible candidate pool, cosine scores and cutoff5**:

- Flat depth2 versus adaptive maximum actual CARD configured depth across each
  authored clause's actual classifier archetype, clipped to5. Categories here
  mean `information_extraction`, `knowledge_update`, `multi_session_reasoning`,
  `temporal_reasoning`, **not topic labels**. Documents have explicit synthetic
  evidence-archetype annotations; category coverage counts requested archetypes
  represented, not correctness. Multiple clauses use a max-depth union; no learned
  multicategory classifier or guaranteed category quota is implemented.
- TRS off/on: descending cosine first, anchor-span epsilon0.005 groups only.
  Within a group, use the actual sealed research helper's rounded root+0.5hop1+
  0.25hop2 arithmetic; no cross-group promotion. Equal stream scores use exact
  document-ID ascending order and remain insufficient to resolve a semantic tie.
  The original helper choosesB when equal: this harness never consumes its winner.
  TRS means this **Thermal Reasoning Substrate** package, not the unrelated fear
  research `TemporalReliabilityScore` synonym.

Actual `CardRouter.execute_card_retrieval` is also invoked as a **separate sanity
receipt** with the same eligibility-prefiltered vectors and a synthetic whitespace
counter. Its full strategies and budgets are not the factorial intervention:
recency entity grouping and temporal display ordering differ. Neither this
reference nor its timestamp ordering establishes canonical current revisions.
The fixture's `current`/source/time labels are trusted synthetic assumptions.

## Authority / conflict / selective output

Exact synthetic principal/workspace/work-personal labels, source eligibility,
current-record flag and as-of exclusion happen before ranking and graph creation.
Foreign/source-denied/future records cannot contribute neighbors or appear in
context. **These flags are not live TenantAccess, real authentication or consent.**
A live adapter must supply independently current authorized candidates, canonical
revision bindings and fresh purpose permits; no such adapter is enabled.

Requested entity/attributes are part of the explicit task contract, not qrels.
Any conflicting eligible current values for a requested field force abstention;
all requested fields must be present. Missing evidence cannot be repaired by a
higher score, heat or imagination. Admission then uses minimum required cosine
>=0.2 and required-vs-other margin>=0.02, or a TRS stream margin>=0.1 **only inside
the declared semantic epsilon group**. Exact unresolved stream ties abstain.
The original fixed parameters were frozen before actual embeddings/generation, not fitted. The requested diagnostic grid [0,.02,.05,.1,.2] was added after the embedding completion notification but before this evaluator inspected vectors/rankings; protocol records that timing. The fixed.02 condition, not a best observed grid point, controls context export.
These are **uncalibrated selective score thresholds**, not reliability,
probability, intent, factual truth or authorization. Heat is not confidence and
is not used by the TRS helper arithmetic. Every output denies action authority.

Gold qrels/required IDs/expected values are read only after selection and gating.
A regression changes all golds without changing a selected document or gate.
Accuracy is exact deterministic field-map agreement among accepted fixture cases;
no LLM answer quality or calibrated abstention is established. Coverage, false
abstentions and expected-abstention counts remain separate. Contradiction queries
have relevant documents and can score high MRR while safely abstaining.

MRR@5/graded NDCG@5/recall use the previous bounded offline metric contract;
7positive-qrel queries form the MRR denominator,1no-positive case is separate.
Required-evidence IDs and selected category coverage are reported per query.
Category coverage mean includes all8 queries; noanswer contributes0. Context
bytes/document counts are present. Shared eligibility, cosine and stream
precompute execute once per query, even for off arms; arm ordering/gating are
timed separately. **There is no matched per-arm total latency or GPU speed claim.**

## Negative tests and limits

Tests cover tie groups/nontransitive near-tie chains, equal-score deterministic
fallback, multi-archetype field coverage, contradiction/noanswer abstention,
foreign/denied/future exclusion, heat-independent scores, duplicate graph nodes,
wrong dense neighborhoods amplifying the wrong candidate, vector corruption,
scope and numeric rejection, gold-independent gates and immutable inputs.
A high-density wrong neighborhood can win TRS; that counterexample is retained.
Coherence is not truth, and graph authoring/degree remains a confound. The examples
were constructed to exercise boundaries; their arithmetic is not an independent
performance comparison or quality improvement claim. No model/token compression,
production admission, confidence calibration or deployment follows.

## First offline receipts

Authored vectors: adaptive/off MRR0.928571, recall1, NDCG0.947276, coverage5/8;
adaptive/on MRR1, recall1, NDCG1, coverage6/8. Flat/off MRR0.928571,
recall0.952381, NDCG0.913756, coverage4/8; flat/on MRR1, recall0.952381,
NDCG0.966480, coverage5/8. Accepted field maps match fixture golds. These are
constructed boundary examples, **not independent measured retrieval gains**.

A separately supplied pinned Nomic batch was evaluated without changing the
corpus or scoring policy. All arms have MRR1; adaptive recall/NDCG1 versus
flat recall0.952381/NDCG0.966480 (flat misses one multicategory field). Adaptive
coverage6/8 versus flat5/8, with accepted fixture field-map accuracy1. All arms
abstain on current-value contradiction and missing requested evidence. The actual
Nomic equilibrium query is **not a semantic tie**, and TRSoff/on contexts match
exactly for three of the four model-evaluation cases. The noanswer pair reorders
distractors: its off/on context SHA256 prefixes are `a8f455579581` and
`a7a4136adcb3`. Thus there are **five unique exact task/context requests**,
representing eight logical cells, not four unique requests. Only byte-identical
prompts can be reused; equal selected-ID sets or gate outcomes are insufficient.
No actual-vector TRS ranking/accuracy gain was observed; its noanswer reorder
does not supply missing evidence. The initial four-request dedup assertion failed
before generation, with no API call or plan written, and is retained as a method
correction. Actual generation execution is separately recorded by the producer. Actual producer/model outcomes are separately
owned receipts; this runner never calls models.

The confidence grid is an exposed diagnostic, not calibration or threshold
selection. It reports coverage, selective fixture exact-match, false abstentions,
unsafe fixture acceptances and missing/conflict/margin reasons at all five fixed
thresholds. Neither full coverage nor accuracy on8 authored cases supports a
probability or production admission claim. The grid must not be optimized on
these same outcomes.

## Actual local embedding/model receipt — 5 December 2026

`observed-local-summary.json` contains the selected-source metrics, fixed
confidence-grid diagnostics, raw five model outputs and their checks. Exact
synthetic model prompts and logical-cell reuse are in `model-inputs.json` and
`model-plan.json`. Input/fixture/evaluator/model digests are recorded. Raw backend
receipts and full vectors are preserved separately in the operator's private
artifact bundle; no host address, credentials or personal records are published.

One actual `nomic-embed-text:v1.5` batch embedded all26 prefixed strings into768
components. HTTP completion1.586601s, including reported load1.368070s and312
prompt tokens. Intel admission stopped twice before issuing any embedding
request because another session's model occupied that endpoint; both zero-request
failures are preserved. The admitted batch and subsequent `loci-coder:7b` calls
used the NVIDIA lane. No Intel eviction, combined-VRAM or dual-GPU speed claim.
Backend reported full GPU residency; that is not independent kernel tracing.

The model phase used five unique prompts for eight logical cells. Three exact
pairs share one response each; noanswer differs in distractor order and was
measured separately. These shared responses are **not independent replications**.
The original plan's four-prompt assertion failed before calls and was corrected;
no prompt or fixture was retuned after a model outcome. Actual model options:
temperature0, seed42, context4096, output cap96, JSON response. Only selected
references, requested field names and the task were sent, never gold answers,
qrels or deterministic accept/reject labels.

| Unique request | Raw outcome | HTTP completion |
|---|---|---:|
| Multicategory | All three requested fields and source IDs correct | 3.054340s |
| Equilibrium candidate | Correct supplied colour and citation | 0.572476s |
| Contradiction | Null answer, consistent abstention | 0.321428s |
| Noanswer, TRS-on distractor order | Invented `green` while `abstain=true`; rejected | 0.434172s |
| Noanswer, TRS-off distractor order | Null answer, consistent abstention | 0.341161s |

Four of five unique outputs pass the fixture answer/refusal checks. This is not
an accuracy estimate or a statistically supported causal TRS comparison. An
unsupported value must not be hidden by a model's self-reported abstention flag.
`validate_model_output.py` rejects that inconsistency, unknown/duplicate citations,
unsupported values and conflicts among selected sources. It sees no gold labels;
expected answers are used later by the scorer. The validator is research-only:
it is not wired into Arc, MCP or a real authenticated release boundary. It cannot
check omitted-source conflicts, live authorization or provenance authenticity.
Original failed output is retained; there was no corrective model rerun.

Five-request median0.434172s; nearest-rank p95/max3.054340s. Cold load, prefill and
cache effects are included; n5 does not establish stable tail latency, p95 gains,
a model confidence probability or an end-to-end retrieval/generation speedup.
Provider generation counts total1375 prompt and182 output tokens, not a Cloud
credit-savings measurement. CPU ranking timings exclude these model calls and
separate shared eligibility/cosine/TRS precomputation from arm-only operations.

At the fixed0.02 margin, adaptive depth covers6/8 cases versus flat5/8, with exact
field-map agreement on accepted authored cases. Increasing the diagnostic margin
to0.2 reduces both to2/8; no threshold was selected from these exposed outcomes.
The model's noanswer failure and the original compression-preservation failures
remain unresolved quality evidence. No production admission, deployment, private
memory ingestion, automatic training or old-study rerun follows from this run.
