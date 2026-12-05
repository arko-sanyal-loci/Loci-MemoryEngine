# Legacy goodwill boundary prerequisite — 2026-12-04

This is a bounded prerequisite to the received-value gratitude design in
`docs/reviews/gratitude-20261204/RECEIVED-VALUE-DESIGN.md`, not its runtime
implementation. B6 method goodwill, B7 gratitude and factual trust stay distinct.

The B6 writer now rejects nonfinite/non-real/bool numeric evidence, negative
weights, nonboolean permanence flags, weighted overflow and formative accumulation
overflow before changing ledger state. Otherwise-valid finite nonpositive deltas retain their
legacy no-op behavior. The active-value query rejects invalid dates. Method
registration and positive/restoration wrappers validate before creating method or
root-cause metadata. Existing finite decay and non-offsetting clearance remain.
This does not authenticate evidence, deduplicate unidentified events, validate
manually injected private state or add historical time semantics to formative totals.

The direct `record_goodwill` RPC previously called nonexistent
`record_goodwill_action`. It now returns JSON-RPC error -32004, with the original
request ID, explaining that scoped reviewed admission is required. It deliberately
does not reinterpret asserted actor/action IDs as authorization or silently route
writes into the process-global ledger. Existing callers relying on this broken
endpoint receive a structured unavailable response. No new RPC write capability
or authenticated tenant admission is supplied by this patch.

Validation on main 00af56e9c4961c03950761ad58ad170691bcaac5:
526 tests passed, 8 Ollama tests skipped and 8 subtests passed. Targeted boundary
and existing unified-core tests: 30 passed. Lint has no new diagnostics and the
engine manifest is regenerated. RPC regression invokes the real handler in a
subprocess with temporary fixture storage; no live daemon is started.

Remaining: exact recipient-owned reviewed receipts in the existing append-only
TenantStore; provenance/outcome/acknowledgment verification; unit-preserving
weighted attribution and idempotence; current revocable consent; safe compatibility
migration; independently reviewed bounded voluntary-return options. Existing B7
unbounded allocation is not connected to new automation. No automatic rewards,
repayment debt, cross-user profiles, trust changes, outbound messages or live
service/database changes occur here.

Independent review found an unknown-method query date fast path; validation now
precedes that path in both public queries, with two regressions. The numeric
ledger atomicity and fail-closed RPC scope were also reviewed.
