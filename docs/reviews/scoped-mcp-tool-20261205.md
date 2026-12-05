# Scoped read-only MCP tool adapter — optional source stage

Base: local `00524dc6a66d466c3555474db8d8fe2452eee69c`, published engine PR37
head `5d3e7790`, matching tree `1463b1b98cee38194bfe03595200c0e2f6d13b5a`.
No listener, HTTP route, stdio loop, SDK server, OAuth provider, Codex attachment,
service change, ingestion, model call or deployment is supplied or activated.
This is one callable tool **adapter**, not a complete MCP implementation.

## Why legacy code is not imported or mounted

`loci_engine/mcp_server.py` constructs a global shared `StorageEngine` at import.
Its existing tools are not canonical per-user TenantAccess boundaries. The separate
coordination-bus MCP adapter exposes agent/task state; that is not a replacement
for scoped human memory. Neither legacy adapter is imported by this module.
Package initialization can transitively import legacy storage **classes**; this
change does not claim that no storage module is imported. A fresh subprocess test
instead guards StorageEngine construction, legacy-server imports and ambient file
creation explicitly.

The source `systemd/loci-mcp.service` pairs `StandardInput=null` with a server
that iterates stdin, plus `Restart=always`/3seconds. If used as-is it cannot provide
an interactive stdio MCP channel and may restart on EOF. It is a separate source
deployment flaw, not evidence of a running workstation fault: the independent
workstation audit found system/user units absent/inactive with0restarts. No unit
or service was modified, started or stopped here.

## Explicit small interface

`ScopedFactTool(TenantAccess, workspace=..., scope=..., count_tokens=...,
tokenizer_ref=..., max_tokens=..., authorize_read=..., max_attributes=16)`
requires trusted operator configuration. `descriptor()` returns one fresh schema
and read-only hints. `call(arguments, credential=transport_injected_credential)`
accepts **only** exact `entity_id` and `attributes`; no user-selected principal,
workspace, scope, tokenizer, budget, permit, approval or credential field exists.
The future transport must bind a real verified credential to each invocation;
a string passed by an untrusted caller is not authentication.

Arguments and operator configuration/callback references are captured before
callbacks. Labels are exact, bounded UTF-8 and reject control characters; arrays
are bounded, unique and snapshotted. Descriptor mutation cannot alter enforcement.
The exact request hash also binds fixed workspace/scope and tokenizer/allocation.

A trusted `authorize_read(identity, issuer_subject_pair, request_hash, purpose)`
callback must return a current exact `PurposeReadPermit` for
`mcp_scoped_fact_read_v1`, including consent reference, expiry and strict revocation.
The callback is responsible for genuine server-side purpose approval. No model/tool
argument, role string, source text or annotation can fabricate that approval.
Issuer/sub and principal are pinned across reads, including transient remapping;
current purpose and post-purpose membership/get policies are rechecked. Read-only
repeated invocations are allowed only through fresh current checks each time;
there is no cached approval or single-use action authority.

`ScopedFactRecall` supplies current version/citation resolution, whole-bundle
completion and mandatory exact-context tokenizer admission. Missing, withdrawn,
conflicted, malformed, changed or over-budget evidence returns no partial context,
or denies when it changes during preparation. Extra final current source-reference
checks follow explicit purpose/identity callbacks. A conservative deadline tracks
observed session, purpose, membership and actual valid get-grant expiries; its
final clock check runs after complete result serialization and the byte cap.
A permission or source change observed during checks denies, without old history
or heat/similarity fallback.

These checks are **not one atomic multi-record/policy transaction**. A callback for
a later source may race a change to an earlier source; an external policy can
change immediately after its last admission check. This cannot revoke already
read/disclosed data or defend against same-UID/root compromise. Production use
requiring cancellation/linearizable snapshots needs a separate authoritative
transactional admission boundary. No stronger claim is made by the adapter.

## Read-only and existing-store contract

The opt-in tool uses canonical **existing-only** source access. Defaults in legacy
callers remain unchanged. Missing store/directory/file or an empty/uninitialized
SQLite file is refused; read invocation must not create an owner directory,
SQLite database or bootstrap schema. This is stronger than a path-exists precheck:
existing-only connection admission must check inside the canonical storage path.
It is not SQLite `immutable=1`, which could ignore live WAL data.

CAL staging's two current-source reads also explicitly use existing-only mode.
Denied cross-user/workspace/scope references and missing/empty stores cannot
initialize a new canonical database while attempting to review a proposal.
Storage failures are surfaced as a generic source-unavailable denial. This does
not change legacy storage defaults or automatically opt in Arc/other consumers.

Existing canonical reads can still take SQLite locks or create/update legitimate
journal/WAL/SHM connection metadata. “Read-only” means no record/schema/bootstrap
or other logical memory write here, **not** zero filesystem metadata effects on an
existing active SQLite database. No production database was opened during this
engineering stage; tests use disposable synthetic canonical stores only.

## Budget, result and evidence handling

The trusted tokenizer counts only the exact returned `context_text`, **not** the
whole MCP wire result, chat template, output reserve or a savings claim. The adapter
also caps the complete serialized tool result at256KiB. Its standard-shaped
`structuredContent` contains the evidence once; `content` is a short generic warning,
not a duplicate evidence payload. A consumer must support structuredContent; no
backward-compatible legacy client behavior is asserted. Every result explicitly
denies action authority, truth attestation and production admission.

Source text is **untrusted evidence**, even when its canonical reference and access
are verified. It must never be promoted to a system instruction or tool command.
Client prompt-injection handling, safe rendering, logging/redaction and secure
transport are separate gates. Raw credentials are neither echoed in results nor
included in surfaced provider-error text by this adapter.

## MCP guidance and remaining gates

Official MCP2025-11-25 [Tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)
and [Authorization](https://modelcontextprotocol.io/specification/2025-11-25/basic/authorization)
separate tool contracts and transport authorization. Annotations are untrusted
hints, not security enforcement. HTTP OAuth resource-server requirements differ
from stdio environment credentials; this adapter implements neither transport.
Do not expose the old global server or claim full conformance, live OAuth, Codex
attachment, user consent or a configured listening endpoint from this source stage.

Focused tests cover current citations, no partial evidence/budget fallback,
fixed scope/tenant boundaries, strict arguments, descriptor mutation, callback
argument/config mutation, exact purpose/revocation/rebinding, source corrections,
read replay with fresh consent, deadline expiry after serialization, sanitized
errors, and fresh import without legacy instantiation. Existing-only missing/empty
store regressions are mandatory before publication. No GPU or frozen study is
required to validate this structural boundary.

Final focused verification: **71 tests and58 subtests passed**, including17 adapter
cases, the8 new existing-only cases, canonical access/fact/current-record checks
and both manifest checks. The escaped-source regression proves the context is
below196608 bytes while the complete outer result exceeds262144, then denies
without returning a partial result. Expiry tests independently advance the clock
past session, membership or get-grant lifetime during final serialization, with a
longer purpose permit, and deny. Push lint reports no new errors (12 previously
known unused warnings). These are synthetic CPU checks, not a live MCP handshake,
OAuth validation, client attachment or deployment result.
