# Opt-in durable delivery tracking — 4 December 2026

This stage records delivery uncertainty in the existing coordination SQLite
file. It creates no additional authoritative profile database, copies no payload
into its tracking rows, starts no worker and exposes no new MCP/HTTP tool.

A trusted server may opt in with `delivery_target=<stable ASCII identifier>` and
an object providing a callable `memory_sink.record_event`. Invalid combinations
must fail before opening a database. The identifier labels a configured delivery
target; it is neither a human identity nor destination authorization. Omitting
it preserves legacy untracked callback behavior. Initialization still adds the
empty tracking table when opening an existing coordination database; enabling
tracking controls rows/transitions, not that additive schema setup. Old events/callback outcomes are
not automatically backfilled, guessed or re-signed.

For eligible events in tracked mode, the event and its pending target association
are inserted in the same transaction as any TaskBoard mutation. A callback runs
only after that transaction commits and after a separate attempt marker commits.
Its captured callback, detached signed event and target association do not follow
later attribute changes to another sink/target. Public tracking transitions do not
retarget existing records.

- `pending`: no committed attempt marker yet. The process may have stopped after
  queuing; this is not permission to retry or send private content.
- `attempting`: the marker committed; the callback may not have started, may be
  running, or may have returned before status persistence failed. Reconcile.
- `callback_returned`: the configured callback returned normally and this marker
  was stored. This is not independent proof of destination durability, truth,
  user consent, current eligibility or exactly-once external effects.
- `unknown`: callback/tracking failed after event commit. Reconcile before retry.

`delivery_record(event_id, target_id=...)` is a trusted-library metadata read for
that exact event/target. It returns no event payload and is not a user-account
authorization API. Restart and duplicate event acceptance never invoke old
callbacks automatically. There is no reset/retry/retarget/resolve endpoint or
background dispatcher in this patch. Existing rows and event bodies stay in place.

Attempt-marker failure must prevent the callback from being invoked. Errors after
event commit report committed-but-delivery-unknown identifiers, including target,
rather than imply that task/event state rolled back. If the process dies during a
callback, `attempting` survives even if no exception handler ran. Wall-clock tracking timestamps are not monotonic sequence proofs. A failed callback
batch can leave later committed rows pending; reconcile the whole batch. SQLite
I/O/commit acknowledgments can themselves be uncertain. Raw database modification
by the service OS user/root remains outside the protection boundary.

## Before any recovery or private-memory admission

Recovery needs a separate trusted adapter that re-verifies source envelopes, exact
sink identity, current human/workspace grants and destination receipts/idempotency
before deciding whether anything may be sent. An uncertain callback cannot be
safely repeated just because it timed out. Target labels, project permissions,
startup configuration and historical signatures do not replace those grants.
Private filesystem guards, key/history migration, canonical owner mapping and
production availability/quality gates remain open. Protected backup/restore and
source receipts must retain these tracking rows alongside their signed events.

This is durable outbox **tracking**, not a completed recovery service or guarantee
of ordered/exactly-once delivery. No real user records, credentials, model call,
service activation or production database migration is included.

Validation:113 focused coordination cases and867 full-suite tests passed on
Python3.12, with8 cloud-runner Ollama integration skips and8 subtests. Lint/diff
checks passed. New cases cover interrupted pending/attempting states across
restart, callback success/failure/status-write faults, failed marker preventing
invocation, task/event/outbox rollback, exact-target filtering/capture, duplicates,
invalid configuration before database creation and admitted UUID-wrapper lookups.
Independent review reran39 tracking/atomic cases with no blocking finding in this
bounded scope. No real callback destination or live service was used.
