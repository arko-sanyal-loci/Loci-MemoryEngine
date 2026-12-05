# Closed quote output proposals

Follow-up to EnginePR41 head6149a30e: the original local diagnostic responses used
inconsistent contact schemas. This optional source module standardizes **literal
quote proposals** instead of coercing those responses into contact/fact records.
The initial guard stage used no live model or private stream. A subsequent single fictional local-provider compatibility check is recorded separately in research/stream_schema_provider/20261205/REPORT.md.

`quote_output_schema(operator_fields, trusted_plan)` produces an optional local
provider JSON grammar. Every field is required and maps to0–3 quote references.
An empty array means no proposed quote, not proof that a fact does not exist.
Items contain only point_id and exact selected quote; extra properties/free prose
are prohibited. There are1–8 bounded operator-defined field names and at most7
selected points. The server must derive the field manifest, not accept privileged
field/action meanings from model text.

`validate_quote_output(raw, fields=..., plan=...)` independently validates the
actual response. It enforces strict bounded JSON with unique keys, no nonfinite
constants, exact shape, selected point membership, exact quotation and source
record/revision/hash/character-offset metadata. It refuses failed/unknown retrieval
gates, review conflicts, changed contexts and unselected/duplicate references.
No legacy shape is silently converted. Both original diagnostic outputs now fail
this new shape, as expected; they remain preserved unchanged as evidence that the
model prompt/grammar must be migrated before a future provider can use it.

The result is a review proposal with source citation metadata, selected-context
hash, explicit field_relevance_verified=False and requires_semantic_and_CAL_review.
All fact-promotion, contact-creation, persistence, authorization and production
flags remainFalse. This is a membership/schema check, **not semantic entailment**:
a contact quote can syntactically occupy a deadline field, and the validator
explicitly refuses to certify that relevance. Nor does a literal quote prove
truth, authorship, consent, current revision or safe instructions. No quote text
is executed or treated as operator policy by this module.

The caller's trusted plan/points must come from independently current authorized
sources. These in-memory dictionaries are not authenticated capabilities; request
bodies can fabricate them. Before private disclosure/learning, use actual current
identity/purpose admission and CAL rechecks; after canonical corrections, never
reuse a stale plan merely because its JSON is internally consistent. External
policy and storage are still not one atomic transaction. No endpoint, model
attachment, learning loop execution or permission shortcut is added.

Regression cases cover valid exact provenance, unknown fields, extra/free-prose
or coerced shapes, unselected/nonliteral/duplicate references, failed gates,
context/revision/hash-shape/offset mutations, duplicate JSON keys, nonfinite/deep/
overlarge JSON, bounded manifests, both historic invalid diagnostic responses and
the deliberately limited membership-versus-entailment case.

Final focused checks:155 tests and57 subtests passed, including canonical access/
storage, stream/CAL/CARD, semantic relevance, normalization and manifest checks.
Push lint has no new errors (12 known unused warnings); diff check passes. No
model call, live private-source read, service update, merge or deployment occurred.
