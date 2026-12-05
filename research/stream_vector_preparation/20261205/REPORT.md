# Request-local vector preparation: matched CPU measurement

Follow-up to Engine PR41's exact baseline remote402b808b (local5dd1063b), whose
20-source/12-query fictional Nomic probe and original results remain unchanged.
This addresses the measured repeated normalization cost; it does not tune quality
or loosen the two failed relevance/margin gates.

`normalized_embedding` extracts the existing stable finite/nonzero normalization
arithmetic. The stream planner prepares each query, source and category anchor
once per request, then reuses those unit vectors for clamped fsum dot products.
No normalization cache survives a call. No new persistent state, cross-user cache,
vector database, model request, weight download, physical tier move, source
admission or permission is added. The ordinary cosine API retains its validation
and arithmetic. Old semantic/stream files are preserved here as baseline snapshots;
the benchmark explicitly binds the baseline to its original cosine implementation.

## Protocol and observed result

The source/protocol hashes were saved before timing. Both versions use the exact
retained37-vector Nomic batch from the prior local workstation receipt; its model,
input and fixture hashes are checked.24 fixed/adaptive query outputs were compared
as full Python objects before timing: **all exactly equal**, including floating
scores, ordering, selected text, topic counts and review decisions. This finite
check is not a proof for all possible inputs or a new held-out quality study.

Seven alternating-order repetitions per arm,12 adaptive queries per batch, Cloud
CPU, no inference or provider I/O:

| Arm | Median12-query batch | Median individual query |
|---|---:|---:|
| Original arithmetic |0.996669s|80.105ms|
| Prepared per request |0.164772s|13.694ms|

The median batch is **83.47% shorter**. All raw repetitions, exact-equivalence
checks, input hashes and frozen protocol are retained. Odd repetition count means
baseline runs first4times and prepared first3times; no statistical significance
or end-to-end generation/token/credit savings are claimed. This is a local CPU
implementation-cost improvement on the same known workload, not improved MRR or
new GPU speed. Prior perfect retrieval scores retain all of their small-fixture
limitations. Adaptive depth's extra context and failed gates are unchanged.

## Validation and remaining work

New tests cover finite/nonzero huge/subnormal vectors, strict malformed components,
unit magnitude/direction, one preparation per vector per request, absence of a
cross-request cache and visibility of subsequent input changes. Existing stream,
canonical storage/access, CAL, CARD, semantic relevance and manifest checks run
alongside them. Live OAuth/purpose admission and provider/global-compute wiring
remain disabled; source progress does not establish production readiness.

For reproduction, set PYTHONPATH to this checkout and run `benchmark.py` with the
retained raw vectors JSON and a NEW results path. This CPU-only script makes no
model/API calls. The historical source hashes in the earlier stream report's
frozen-protocol refer to commit402b808b, before this change; use these baseline
snapshots or that Git revision when checking them, not today's optimized files.

Final focused validation:146 tests and40 subtests pass. Push lint reports no new
errors (12 known unused warnings); manifest and diff checks pass. No original
model study was rerun and no live private source was read.
