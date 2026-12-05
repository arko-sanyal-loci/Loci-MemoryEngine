# Stream lifecycle and consent-epoch boundaries

This extends PR12's repaired journal/stream source d43d999, not the newer unified
candidate. No live journal, owner mapping, profile import or extra database is
created. The original worktree and all existing journal rows remain untouched.

ConversationStreamAdapter now bounds active turns (default1024, maximum16384)
and its process-local dedupe/uncertainty cache (default4096, maximum65536).
Duplicate starts preserve the existing counter/consent version; capacity rejects
new turns without evicting active ones. Delta counters saturate. Limits require
strict positive bounded integers. Bounds apply to adapter state, not journal I/O
or the cost of full historical integrity verification.

Active turns capture a positive consent version only for exact granted=True.
Completion must still have the same grant/version. A denied completion remains
discarded and remembered within the bounded cache; a later grant does not revive
it there. The initial proposal to make denied completions retryable was rejected
because it could turn later consent into retrospective admission.

append_features accepts an optional expected_consent_version. The adapter always
supplies the admitted turn version. RagAppendixJournal checks it against the read
state, then its existing BEGIN IMMEDIATE chain/consent check verifies the same
version under the write lock. This closes revoke/regrant between the adapter
check and write. Direct legacy callers omitting the optional argument retain their
old semantics; this is not proof of epoch safety for all ingestion paths. Protocol
implementers must support and honor the keyword; no unsafe legacy fallback occurs.

The protocol has no durable turn/transaction ID. A backend can commit and then
lose its reply; therefore an append exception or absent/malformed acknowledgment
returns write_outcome_unknown, journaled=None, requires_reconciliation=True.
The same cached completion redelivery returns that result even without a new
start, without appending again. This status intentionally cannot assert whether a
write occurred. Acknowledgment shape is not independent proof of durable commit.
No raw exception text or feature payload is retained in this cache.

These are serialized, non-reentrant calls over a trusted backend. Cache eviction,
process restart or discard_all loses process-local dedupe/uncertainty knowledge;
reconcile with authoritative storage before replay. This is not exactly-once
storage, durable reconnect identity, an authentication provider or an OS sandbox.
Scope labels user/environment do not identify a principal/workspace or imply a
work/personal mapping. Each trusted owner/context needs its own bound adapter.
Authenticated per-operation policy, durable IDs and canonical-store migration
remain required before external/private deployment.

Tests:337 passed,8 cloud-runner Ollama skips on this older source branch;52 focused
journal/stream cases passed. Changed-file pyflakes/diff checks passed. Existing
engine manifest is unchanged because only rag/tests/docs changed. Real disposable
SQLite tests cover regrant while active and between status/write, preserving chain
integrity and zero feature rows; synthetic backends cover exceptions before/after
write, missing acknowledgments, immediate replay, resource bounds, malformed
consent and invalid timestamps. No model inference or private data was used.

The stack still targets PR10's branch; its workflow targets PRs to main, so this
update does not automatically obtain the unified candidate's CI coverage. Full
combined validation is a separate integration step. No misleading readiness claim.
