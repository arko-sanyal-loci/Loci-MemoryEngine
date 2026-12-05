# Atomic task state and signed event writes — 4 December 2026

A synthetic committed-source baseline (local8462c91, exact tested tree equivalent
to published bdd195a7) reproduced both failures: two separate SQLite connections
were each granted the same task after simultaneous owner reads; an injected event
publication failure left a newly created task without its event. No real queue,
private records, service or model was used.

Public TaskBoard mutations now compose their owner/state checks, row changes and
signed event insertion inside one BEGIN IMMEDIATE transaction. This covers create,
claim, heartbeat, completion, review request/approval and conflict creation. SQLite
serializes independent connections before the claim check; a shared-instance
reentrant lock also serializes its connection and public reads. Sender sequence
allocation and publish/accept participate in the same transaction; inner calls do
not commit. Failed nested writes poison the outer transaction even if caught.
An unmanaged caller transaction is rejected without committing or rolling it back.
TaskBoard schema setup no longer uses executescript's implicit commit.

Payloads and paths are detached at admission. Stored signed content and deferred
sink callbacks use the checked snapshot, not later mutations to caller or returned
event mappings. This is storage integrity, not source truth or consent.

## External delivery boundary

An optional MemorySink callback runs after the outer SQLite commit and after the
SQL/instance lock is released. It cannot roll back committed task/event state.
Callback failure raises CommittedDeliveryError with `committed=true`,
`delivery_unknown=true` and event/task/project identifiers. Reconcile those records
and the destination before retrying; idempotent event replay does not redeliver
the sink. Raw sink error text is not the public error message.

Opt-in durable metadata tracking is now available; see
coordination-delivery-tracking-20261204.md. No recovery dispatcher, automatic
sink retry, ordered cross-thread delivery or external exactly-once guarantee is implemented. A crash after commit and before/during a
callback still needs authoritative reconciliation. SQLite commit/connection errors
can also leave a client uncertain; do not infer rollback solely from an error or
blindly repeat task creation. Multiple callback batches can overlap after their
independent commits. Do not use the private transaction helper as a supported
unbounded batching or delivery API. In such a batch the callback loop stops at
its first failure; later committed callbacks may be unattempted. Reconcile the
whole committed batch, not just the event named in that error.
Human identity/workspace/current-consent,
private path guards, key rotation and version/history migration remain gates.
The shared bus is not a private canonical-memory database.

## Synthetic validation scope

Tests inject failure after event insertion for every TaskBoard mutation and compare
all task/event/conflict rows; test an independent-connection claim race with one
winner,32 concurrent same-instance publications, a reader waiting for rollback,
unmanaged transaction rejection, reentrant post-commit sink reads, delivery-unknown
receipts, no implicit sink replay and nested input mutation. Existing project,
review, signature, cursor and Garena staging tests remain enabled. These are
CPU/SQLite correctness checks, not local GPU quality or production throughput.

Validation:88 focused coordination cases and842 full-suite tests passed on
Python3.12, with8 cloud-runner Ollama integration skips and8 subtests. Focused
lint/diff checks passed. Independent review reran14 atomic cases and verified
that a caught inner failure still rolls back the outer transaction. No blocking
regression found within this local task/event boundary; external delivery and
private-consent admission remain incomplete.
