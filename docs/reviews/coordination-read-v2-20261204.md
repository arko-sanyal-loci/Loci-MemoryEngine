# Versioned MCP coordination replay — 4 December 2026

`coordination_read_events_v2(project_id, after_rowid=0, limit=100)` replaces the
unchecked MCP event list and its unsafe cross-sender sequence cursor. It returns
`schema=loci.coordination.read.v2`, visible verified events, `next_after_rowid`,
`has_more` and `historical_integrity_only=true`. Each event includes `cursor_rowid`
and `envelope_schema`. Continue with the returned `next_after_rowid`, even when
`events` is empty. Limit bounds scanned raw rows, not just returned events; a page
containing corrupt or recipient-hidden rows can be empty while `has_more=true`.

The legacy `coordination_list_events` tool now raises a migration error for all
calls; it neither delivers unchecked rows nor silently interprets an old sender
sequence as a database rowid. Clients must explicitly adopt the new tool and
cursor. Start from zero for a reviewed fresh replay; do not reuse a cursor across
database replacement/restore/rebuild without validating the database incarnation.
This patch does not implement a portable or authenticated cursor identity.
Rows whose verification key is absent/rotated are skipped too. Retain originals
and explicit reconciliation receipts; an empty page is not proof that historical
migration is complete. A reviewed replay with restored trusted keys may need a
fresh cursor. Limits bound row count, not a malicious same-UID database file.

The backend checks each row's v2 schema and HMAC, including task_id. Malformed
persisted JSON/types (including nested duplicate fields, nonfinite constants
and overflowing numbers), invalid signatures and v1 rows are excluded independently,
so one damaged row does not abort later delivery. Canonical write/signing also
rejects nonfinite JSON rather than emitting NaN/Infinity. The bounded page advances over
examined invalid rows without deleting or repairing them. The direct `events()`
method remains a raw diagnostic/library API; it is no longer the MCP replay path.

The MCP tool checks the current local reader's agent/project policy before reading
and before returning, and preserves sender/recipient visibility filtering. This
is trusted-agent project authorization, not verified human/workspace/consent
admission. Historical signature validation uses the original issue time; an old
valid signature is not a fresh execution grant or permission to retrieve private
memories. Task/event writes and claim checks now share a serialized transaction.
Durable external sink/outbox delivery, current human consent,
key rotation and private filesystem guards remain release gates. No private
memory queue, new HTTP listener, archival repair or live service is activated.

Synthetic regressions cover different senders with identical sequence numbers,
hidden/corrupt pages followed by visible data, row-level malformed-data isolation,
strict cursor/limit bounds, explicit legacy-tool failure and local project-policy
removal during read. Existing signature, recipient and task-review tests remain.

Validation:74 focused coordination cases and828 full-suite tests passed on
Python3.12, with8 cloud-runner Ollama skips and8 subtests. Focused lint/diff
checks passed. Independent disposable probes confirmed strict duplicate/nested
field and nonfinite/overflow rejection, no row appended for invalid publication,
and continued delivery of later valid rows. No models or live services were used.
