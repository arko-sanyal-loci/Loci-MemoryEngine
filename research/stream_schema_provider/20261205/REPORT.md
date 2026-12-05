# Local schema-provider compatibility — 5 December 2026

This follows EnginePR41 sourcecd35bc33 and tests one **known fictional** question,
not a held-out quality set, private stream, persistent learning or production
admission. The earlier four-call/128-generation studies and failed quality gates
remain unchanged. There was one new bounded generation, zero embedding requests,
zero new weights, no automatic retry and no cloud inference fallback.

## Admission timeline

An initial health read found two resident models and only8068MiB free NVIDIA VRAM.
The request was deferred; no model was unloaded or displaced, no threshold lowered
and no inference issued at that point. The exact quote-only schema, question,
selected context,512prediction-token cap, pinned model digest and protocol were
then saved before the final producer invocation. At its final preflight the lane
had become empty, with14916MiB free,44°C and5%GPU utilization. The existing fixed
headroom gates passed, as did a second no-resident-model check. The one permitted
request was therefore dispatched. This was not a retry after a failed request.

A cooperative file lock prevents this producer's duplicate probes; it is not a
global GPU broker or physical reservation against other processes. Race-free
production multi-agent admission remains separate engineering work. The receipt
is exclusive-create and persists request intent before dispatch; uncertain outcomes
are retained and a second invocation cannot silently overwrite/replay them.

## Observed compatibility

Installed local `loci-coder:7b`, exact digest
`daf0f5720a817732b9c6fc91468dfebc73b03075e620c6983651fcebeb287e16`,
returned completed JSON in5.874seconds HTTP time with284generated tokens and
normal stop (cap512). Immediate Ollama residency is retained in the receipt.
This is neither a throughput comparison nor a general latency estimate.

The unmodified response passed both JSON Schema (jsonschema4.26.0) and the
independent bounded quote validator. All three predeclared reference IDs matched:
- deadline: exact source quote giving12December;
- contact: exact source quote naming the fictional Mira/email;
- safety_steps: exact backup-and-rollback source quote.

All data are explicit fictional fixture evidence. Validation yields only a literal
quote proposal; source truth, ownership/currentness, private use consent and general
field entailment are **not certified**. No contact or memory fact was written.
The grammar is now observed to work for this one installed model/backend, schema
and input. Provider version portability, streaming/cancellation, hard negatives,
multilingual input and held-out semantic quality remain unmeasured.

## Local contract checks and limitations

Ten no-model contract checks passed with expected outcomes, including both earlier
invalid diagnostic shapes. The grammar permits duplicate references while the
manual validator refuses them; mandatory postvalidation must never be removed.
Both grammar and literal validator can accept a valid quote under a semantically
wrong requested field, explicitly leaving field_relevance_verified=False. Thus
schema compliance cannot substitute for semantic/CAL review, current source/purpose
admission or ethics. Unknown fields use empty arrays, not fabricated answers.

The handwritten valid example is labelled as handwritten, separate from the actual
model receipt. Producer admission tests use mocks and make zero network/GPU calls;
they check occupied/low-headroom refusal, pin mismatch, single dispatch, retained
uncertain outcomes and refusal to replay an existing receipt. No service, firewall,
NetworkManager profile, user database, deployment or host OAuth state was changed.

Reproduce contract checks with PYTHONPATH set to the checkout and an already
available compatible jsonschema package; no runtime dependency was added. Run the
producer only as a separately admitted new experiment in a fresh owner-private
folder, never against private sources or an old uncertain receipt. No automatic
production provider wiring or managed Codex-session attachment is introduced.

Final focused run:159 tests and57 subtests pass; push lint reports no new errors
(12 known unused warnings), manifest/diff checks pass. Runtime engine sources and
canonical manifest are unchanged in this research-only follow-up.
