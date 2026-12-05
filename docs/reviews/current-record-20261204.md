# Checked current-record reads — 4 December 2026

`TenantStore.get_record()` returns only the requested current revision's
`record_id`, `revision_id`, `parent_id`, `value`, `content_sha256`, `recorded_at`
and `provenance`, orNone for a genuinely absent record. Existing `get()` behavior
is unchanged. `TenantAccess.get_record()` uses the existing exact current `get`
grant and `expected_identity`; it does not require or bypass a `history` grant.
The parent ID is current-record metadata, not access to the parent's value.

One projection SELECT runs inside `_connect`'s existing BEGIN IMMEDIATE; no nested
transaction is added. It checks latest→revision linkage, most recently appended
revision, immediate parent identity, bounded UTF8/current metadata, aware timestamp
and the SHA256 of the current value. Missing/dangling/foreign/stale projections or
invalid current metadata fail closed without returning a partial record. Historical
value bodies are neither loaded nor returned. This is not a full-history integrity
audit: an older value can be damaged while a valid current record remains readable.

The current supported provenance contract is `application` or the exact bounded
`bound-entries-v1` migration snapshot object with its SHA256; unknown provenance
schemas are rejected rather than guessed. Metadata validation/hash equality does
not prove authorship, consent, source truth or verified outcomes. Same-UID/root
file tampering remains outside the storage security boundary. Reads may initialize
an absent canonical scoped store, exactly as existing get(); this is not an OS
read-only API or a new database type, backup/export or automatic migration.

Synthetic validation uses the locked isolated environment with the current worktree
on Python's import path. Targeted current-record/storage/access checks:50passed;
changed-file pyflakes and diff checks passed. Full combined suite:783passed,8
Cloud-runner Ollama integration skips,8subtests passed (10.62s);27 new
current-record cases. The engine manifest is regenerated. Tests cover correction/parent/hash, strict scope,
revoked get and get-without-history permission, damaged projection/current metadata,
known migration provenance and not loading historical values. Root must review the final diff and publication source hashes before publishing. No real user
records, OAuth setup, live services, model calls or private memory were used.
