# Legacy broker fail-closed guards — 5 December 2026

## What is observed versus deployed

Read-only pinned-host checks found two active workstation user services:
loci-ollama-nvidia and loci-ollama-intel. Both /api/ps responses reported no resident
models; TCP11434/11435 listened only on loopback. Sampled NVIDIA utilization was0%
and memory13MiB at that moment. This is idle metadata, not an optimization result.
No dedicated broker/proxy/Arc listener or user service was observed on that host;
an embedded or ephemeral broker cannot be excluded by this snapshot.

The console's status dashboard is active on loopback8769. Old arc-bus/arc-reports
remain inactive; their23635 restart counts are historical and not evidence of a
current restart loop. Console Ollama11434/11435 requests were unavailable. A separate
8000 listener exists, but these bounded checks did not attribute it; /health did
not return a successful response. No service was stopped/restarted/reconfigured,
no private memory was queried, and no inference/model warmup/pull occurred.
Detailed host/PID/listener receipts remain in private device/cloud reports.

## Source corrections

The original broker constructor warmed a model and accepted an ambient memory
engine, while step-type recall had no user/workspace/consent binding and swallowed
all failures as empty context. Now an attached source is rejected before pool
allocation, even if falsey. stage_memories always raises UnscopedMemoryError,
including when no source is configured. submit also rejects a source attached
later, even when explicit context would have bypassed automatic staging. There is
no boolean unscoped-memory bypass. Construction makes no provider request.

These guards do NOT authenticate caller-supplied Job.prompt/Job.context. The
legacy library is for public/synthetic diagnostics only until a separate protected
dispatcher binds verified issuer/sub, current grants, disclosure consent, exact
task/attempt/model and resource admission. The scoped notes API does not use it.

An explicit finite per-device budget replaces the misleading48GB default. Model,
KV and staging estimates and slot count are validated. Mixed-model tier overrides
are rejected at construction and submission: one weight estimate cannot account
for concurrent different models. Configured limits remain estimates, not measured
physical VRAM admission or a claim about the installed model's true cost.

Configured-capacity check/reservation is atomic. Pending/in-flight/unknown work
counts, including cancellation before the worker's Future is published. Existing
high-grade reservations retain their grade cap against incoming lower-grade jobs.
Unsatisfiable jobs fail immediately; busy admission has a bounded monotonic wait.
Fresh contracts are graded instead of freezing the first step-type prediction.

A fast worker's terminal status is no longer overwritten by RUNNING after
executor.submit returns. Cancellation check and terminal write occur under the
same lock: cancel returning true cannot be undone by a slow JSON parse and then
deliver a result/callback. Speculative flags are retained in slot metadata, avoiding
the previous shutdown AttributeError. Local cancellation does not abort a remote
model; actual in-flight reservations remain held until definitive worker completion.

Provider output requires a string response, done=true, stop finish reason, exact
model and no truncation. A length-limited completion is not accepted as complete.
Transport errors, invalid completion or uncertain executor submission mark UNKNOWN,
retain the reservation and raise UnknownCompletionError from result. There is no
automatic retry/release/reset API. A timeout is not evidence of remote cancellation.
Restarting this in-memory broker loses its quarantine and is not safe reconciliation;
a durable authenticated executor must resolve server work before any new instance
is admitted. This patch deliberately does not provide a production recovery service.

Legacy speculative_dispatch is disabled, not repaired by comparing blueprint step
IDs with random job IDs. Correct scoped identity, durable deduplication/fencing and
nonblocking admission must precede reactivation. The old example is labelled as
historical source, not a working deployment recipe. Explicit public diagnostic Job
submissions remain possible; no automatic queue, private task or cloud fallback runs.

## Limits and validation

The configured counter is not global GPU fencing: other processes, Ollama clients,
device memory/fragmentation and backend parallelism are outside this object.
Job admission and HTTP each have timeouts; these are not one OS-enforced hard
deadline. Callback blocking/uncertain delivery, cross-instance state, queue
fairness and unbounded historical slot metadata still need a new scoped runtime.
Request/token limits and a measured mapping from real context lengths to KV/VRAM
are also absent; static estimates must not be mistaken for those safeguards.
Mutable Python configuration/slot objects are not an in-process security boundary;
do not reconfigure a live instance or discard an UNKNOWN instance to bypass it.
The software counters must never be published as measured GPU usage or an optimal
complexity/speed/reasoning curve. Stats explicitly mark capacity_is_estimated and
private_memory_authorized=false. No real user identity or consent is provisioned.

Reproduction uses mocked provider responses and threading barriers, with no GPU
or network requests:

    python -m pytest -q tests/test_broker_guards.py

Cases include instant completion, eight-way atomic admission, cancellation during
JSON parsing, cancellation before Future publication, timeout quarantine, malformed
responses, mixed models, exact replay denial, impossible budgets and absence of
constructor/recall/speculative provider activity. Independent review reproduced
both cancellation races and confirmed the corrections. Keep the original source
history and negative receipts; these are library correctness tests, not model or
production-admission evidence. No service installation follows from passing them.

Final validation:979 engine tests and92 subtests passed, with8 cloud Ollama skips;
72 Arc OIDC/scoped-note checks passed against the candidate. Final manifest and
broker checks passed20 cases/23 subtests after a docstring-only clarification.
The verified workstation independently passed all18 broker tests on local
Python3.14.4 CPU, with mocked provider I/O. Its broker source SHA-256 is
8376c1e076dc73e3883bbb40076a41489c0478b0d3e6c3c428249a62fa8a049f;
test SHA-256 is0c293c47dfea8da7dc88e2bc649ea1715fe857b77edd3fbc7db8af5241dddd28.
No actual provider request was made by these tests. The source manifest is
8bac7ce645e13352169d7af50260b389c90187f48eb3a01c3989472a65dacd86.
