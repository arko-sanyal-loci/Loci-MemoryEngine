# Completed-stream source ingestion

This optional stage builds on Engine PR39 (remote43514dd9, tested tree40bcab60),
in a new branch. It does not replace or enable the legacy shared SessionIngester
or the separate categorical RAG journal adapter. No existing source files or rows
are migrated. No new shared database is created.

## Implemented path

Provider adapter → `ScopedStreamExtractor.start(credential)` → ordered
`feed(credential, sequence, bytes)` → explicit `complete(credential)` → canonical
`TenantAccess.put(... expected_parent=None)` → ordinary per-identity/workspace/
work-or-personal append-only source revision. Cancel/provider error must call
`cancel()`. A dropped transport must not call complete or replay on reconnect.
Instances are serialized, single-turn, and not reentrant. The hosting adapter
must bound concurrent instances and transport queues; this module's caps are per
instance, not a global capacity broker.

The server supplies authenticated access, fixed workspace/scope, opaque unique
stream ID and provider-derived role; none can be chosen by extracted text or a
model tool call. Role is attribution, not verified ownership or truth. Default
limits:64KiB total UTF-8 bytes,4096 chunks,4096 bytes per chunk. Every chunk must
have the exact next integer sequence, starting at0. Invalid order/type/bounds
abort and clear the buffer rather than silently truncating meaningful content.
Multibyte UTF-8 may cross chunks; strict decoding happens at completion. Empty,
whitespace-only and incomplete/invalid UTF-8 input does not reach storage.
Partial source bytes are retained in volatile memory only; Python clearing does
not guarantee secure erasure from allocator pages or swap.

## Consent and identity

Every start/feed/completion and final put admission freshly checks verified
issuer/subject, mapped principal, exact workspace/scope and put grant. A trusted
`authorize(identity, issuer_subject_pair, stream_id, payload_sha256)` callback
must establish current, explicit consent for completed source storage, with
third-party handling where applicable. It returns an exact `StreamPermit` with
purpose `completed_stream_source_ingestion`, positive consent epoch, consent
reference, expiry and strict revoked=False. During assembly the hash isNone;
at completion it is the exact SHA256 of the received UTF-8 bytes. Consent core
identity/reference/epoch/expiry must stay unchanged. Revoke/regrant cannot revive
that stream. No current consent callback is shipped or fabricated here.

The callback is server-owned code, never a request boolean or client policy.
This API must not be connected to private sessions until the actual OAuth/purpose
consent service and provider lifecycle adapter are separately configured and
reviewed. Email/name/tone, manager status or a source's claim to be Arko cannot
identify its owner. No camera/microphone authorization or capture is provided.

Fresh checks are immediately before storage admission, **not atomic with an
external consent service and SQLite commit**. Stronger cancellation guarantees
require transactional authorization at the actual service boundary. Revocation
blocks future operations; it cannot undo already authorized writes. No automatic
retention/deletion policy is introduced. Returned receipts contain identifiers
and hashes, not source text or raw backend exceptions.

## Provenance and failures

A deterministic stream record ID is namespaced inside the already isolated store.
Create-only expected-parent prevents replay, reconnect or colliding content from
overwriting the first revision. Stored JSON contains exact completed content,
stream ID, attributed role, byte hash, consent reference/epoch, untrusted-source
marker and fact_promotion=False. The normal canonical revision provides record,
revision and serialized content hash. No embeddings, inferred facts, person labels,
confidence scores, authority, model instructions or training updates are created.
Source text is untrusted data even if it contains instruction-shaped content.

The first admitted source write may initialize that user's canonical store; it
requires put permission and explicit source-storage consent. There is no get or
history grant expansion. Semantic extraction/verification, category routing, CAL
review and promotion remain separate: a transcript is evidence of what was said,
not proof that each sentence is true. Current CAL quote checks inspect serialized
record values; a structured source-content citation adapter must be reviewed
before claiming seamless CAL ingestion of decoded text. No such compatibility
or model extraction is silently assumed here.

Once write dispatch begins, exceptions or malformed acknowledgements produce
write_outcome_unknown/persisted=None/requires_reconciliation=True. This includes
create-only collisions and late admission failures conservatively. There is no
automatic retry or duplicate-as-success shortcut. Operators must use independently
current authorized reads to reconcile the exact record/revision/payload before
any deliberate recovery. Identical IDs across scopes/users still address separate
canonical databases. No durable cross-process exactly-once delivery is claimed.

## Verification

Fictional sources and disposable SQLite only: fragmented Unicode, no partial
writes, cancel, empty/malformed data, sequence/cumulative/count limits, consent
revocation/regrant/expiry, identity changes including during callbacks, final
write-admission denial, scope/user separation, minimal put-only grants, create-only
collisions and lost/malformed postcommit replies. No real user stream, live service,
model request or GPU job was used. This byte assembly/SQLite workload needs no GPU;
future semantic Nomic/model jobs must use separately admitted local compute.

Final focused run: **86 tests and29 subtests passed**, including canonical access/
storage, both existing stream adapters, CAL staging and manifest regressions. Lint
has no new errors (12 known unused warnings); diff check passes. A policy reread
after purpose callbacks rejects membership/mapping changes before admission; this
does not claim atomicity with independent external services.
