# Coordination envelope v2 — 4 December 2026

`loci.task.v2` includes `task_id` in the canonical HMAC input, including explicit
null when no task is bound. The previous v1 input omitted task identity, so its
signature did not authenticate the task association. Changing a v2 task ID now
fails admission and verified replay. This change does not authenticate the truth
of a payload, authorize an executor or establish user consent.

Admission rejects v1 schema envelopes before accepting their signatures.
`verified_events()` excludes v1 rows; it does not rewrite, upgrade or re-sign
stored history. The legacy diagnostic `events()` API still returns raw archived
rows without schema/signature verification. The follow-up versioned MCP reader
now uses bounded verified pages; the old MCP sequence reader explicitly rejects
calls. See coordination-read-v2-20261204.md; signature checks are not current
human consent or execution admission.
Deployments must explicitly inventory and preserve v1 history, coordinate all
producer/consumer versions and keys, and design any version/history/key migration
before cutover. Re-signing old task IDs would not retroactively prove the original
task association. No history migration or production activation is included.

The bus remains trusted-agent/project coordination, not an admitted multiuser
queue. It lacks canonical verified user/workspace/current-consent admission,
durable external sink/outbox delivery, current human-policy checks on verified
replay and canonical private storage-path guards. Task state/event writes and
lease checks now share a serialized transaction; see coordination-atomic-state-20261204.md. Process-local keys/policies and key rotation/restart behavior
also need an explicit deployment contract. Existing HMAC, project/operation
allowlists, replay detection, payload bounds, leases and reviewer gates remain
useful within their existing local trust boundary.

Synthetic regressions cover v2 task-ID tampering at admission and verified read,
genuine v2 idempotent replay, rejection of a correctly signed legacy-v1 envelope,
and preservation/exclusion of a restored v1 history row. No services, private
archives, live user records or model inference were used.

Focused coordination tests:33 passed. Full combined Python3.12 suite:787 passed,
8 cloud-runner Ollama integration skips,8 subtests; changed-file lint and diff
checks passed. The engine manifest was regenerated for the Glassbox header
correction. These checks do not admit the unresolved delivery/user-policy paths.
