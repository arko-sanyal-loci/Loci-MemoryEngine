# Coordination source reconciliation and admission — 4 December 2026

## Archived console services

A metadata/source-only console pass found eight byte-identical `arcbus.py` copies
(SHA256e6a1c66df42645b9548f3b8e6f7d10462665c28df50e80f45b9f3c2d7fefec19)
and five identical `serve-reports.py` copies
(SHA2563540571b750e4fd880348de14b25891ea1c35f66679d620dbb05b2334e689f15).
Their configured live source paths are absent. These hashes identify examined
source bytes, not release approval, authorship, ownership of events or consent.

A local disposable HTTP probe of the archived bus used only a synthetic temporary
log and loopback ephemeral port: an unregistered agent claimed a task, a different
unregistered agent completed it, and unauthenticated state retrieval succeeded.
All three events still passed the bus hash-chain verification. Neither inference
nor Git sync was invoked; no archived events or private memories were read. Source
inspection also found a configurable inference URL and a GET `/sync` action that
can commit/push the whole event log. Therefore copying this code back to satisfy
systemd paths would not establish the required user/consent boundary. It remains
inactive behind reversible missing-source/retry guards; see Arc PR35.

The reports script is a loopback, Host-checked fixed-file allowlist. It has no
verified user login and serves relative report assets; it is not the authenticated
Arc chat service and cannot be promoted as a private multiuser report gateway.
No archived copy was activated or automatically published.

## Current reusable code and remaining barriers

`coordination_bus/` is distinct from the archived script, `loci_engine/glassbox.py`
and the in-process typed `ValueBus`. Reusable protections include startup-bound
MCP agent identity, configured agent/project/operation allowlists, HMAC envelopes,
replay checks, payload limits, leases and reviewer gates. These are trusted-agent
project controls; they do not bind a Google human identity, workspace and current
private-memory grant. Neither project membership nor an agent name grants access
to another user's database or a private payload.

The task-signature fix in this candidate is deliberately protocol-versioned; see
its focused migration note. It does not resolve these separately observed issues:

- MCP now uses a bounded v2 verified replay page and a rowid cursor. The legacy
  sequence tool explicitly fails with migration guidance. These historical HMAC
  checks still are not a current human user/consent or execution gate.
- Historical verification uses issued time, not current human access admission.
  Malformed rows now skip independently and cursor pages advance over them.
  Signature validity still cannot substitute for revocation or eligibility checks.
- Task mutations and signed event insertion now share a BEGIN IMMEDIATE
  transaction; claims check ownership while holding its write lock. External sink
  callbacks still follow commit. Opt-in metadata outbox markers now preserve
  pending/attempting/outcome state, with explicit uncertainty errors, but no
  recovery dispatcher or ordered automatic delivery is implemented.
- Agent secrets/policies are process-local. Restart/key rotation, legacy history
  verification, private file permissions and service identities need an explicit
  migration/key-retention policy. The current SQLite path setup is not the
  canonical TenantStore owner-binding/filesystem guard.

The legacy Glassbox header's claim that even root cannot modify/delete records is
corrected. Hash chains are not root-proof immutability, authenticated ownership or
an access boundary. Private memory must not become a globally shared learning log.

## Required next staging boundary

Use the existing canonical TenantStore for user history. A future authenticated
queue adapter must derive the user/workspace from verified sessions, obtain current
per-operation grants and keep each user's private jobs/outbox/cache/backups isolated.
The shared development bus should carry only authorized project metadata/opaque
references, never inferred ownership, arbitrary private prompts or account grants.
An explicit revocable grant is needed again at payload fetch, model admission and
result delivery; already admitted work has a defined cancellation limit.

Atomic task/lease contention is now covered by synthetic tests. Before deployment,
test durable outbox crash recovery and actual consent-bound delivery,
current revocation before every delivery, two users with the same task IDs, stable
cursor replay across senders, malformed/tampered/legacy records, key rotation and
restore. Existing unknown-write states need authoritative reconciliation, not an
automatic retry that duplicates work. Use pinned local models and preserve the
quality gate; no automatic cloud fallback, private-source ingestion or historical
v1 re-signing is enabled by this review. This document is an admission design and
source evidence, not an installed queue or completed migration.
