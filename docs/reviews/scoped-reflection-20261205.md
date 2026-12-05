# Scoped reflection candidates — 5 December 2026

## Problem and staged behavior

The Sonnet reflection design supplied model-produced lessons, a step-type HOT
cache and caller-string pass/partial promotion. That design is retained as source
history; it is not an authorization layer. This opt-in module does not modify or
wire the legacy modules, call a model, share a cache or promote a fact. It adds
an attempt-bound candidate adapter over the existing TenantAccess/TenantStore.

Every candidate stays epistemic_status=candidate, including after passing tests.
An authenticated test result establishes a runner's statement about an exact
attempt; it does not establish the general lesson or its causal usefulness. Zero,
skipped, failed and errored runs can be retained as historical outcomes without
becoming correctness, moral labels or operational permission. No whole-person
score, confidence estimate, heat rule or GPU-placement policy is introduced.

## Identity, consent and storage

Trusted verifier and current policy callbacks remain the existing TenantAccess
boundary. The adapter pins issuer/subject explicitly for each operation; an alias
to the same internal principal cannot replace the verified session mid-operation
or silently rebind an earlier candidate. Email, text inference, administrator role
and model similarity supply no access shortcut. Caller reflection objects contain
no owner, credential, policy or consent fields.

An exact reflect grant is required alongside get/put. A policy wrapper requires
reflect and the storage operation from the same policy snapshot, and caps its
membership deadline so TenantAccess checks reflect expiry after callbacks. The
operator must provision these new grants intentionally; they are never inferred
from existing get/put grants. Personal scope requires the corresponding explicit
current personal grants, as supplied by the authoritative consent service.

The key is reflection:SHA256([goal_id,task_id,step_type,attempt_id]). The caller
must distinguish real attempts. Corrections require the explicit current parent;
the adapter checks its identity-bound record before writing a correction. Content
hashes do not create unlinked correction keys. There is no global goal registry,
automatic semantic deduplication or uniqueness claim across different attempt IDs.

Canonical values contain the reflection, binding and optional receipt together.
Attaching an outcome appends one CAS-protected revision. It never writes a separate
fact or receipt table. Existing storage history preserves prior candidate bytes;
no heat/TTL pruning or deletion is implemented. Store provenance remains the
established application envelope, with typed reflection provenance inside its value.
The adapter reads one checked current record, not a history dump or list-all query.

## External outcome authority

HMACOutcomeVerifier expects a canonical JSON envelope with payload/signature.
It uses HMAC-SHA256 over the purpose-separated arc.reflection.outcome.v1 domain
and payload, compare_digest, a fresh scoped runner-key lookup and a maximum
one-hour receipt window. Counts must be nonnegative integers with total equal to
passed+failed+skipped+errors. The binding must match issuer, subject, principal,
workspace, scope, exact record/revision/content, goal/task/step/attempt and
contract/artifact/suite/lesson digests. No source file or test output is read by
this module; those hashes are assertions attested by the external runner.

Keys and verifier/permit callbacks are trusted server dependencies. Do not expose
signing keys to model prompts, browsers, agents executing untrusted code or request
objects. HMAC verification inherently gives the server signing capability; use an
asymmetric verifier service when that trust is unsuitable. No production key,
signer, secret file, service or test runner is provisioned by this change.

A distinct exact ReflectionPermit is mandatory. It binds the same current identity,
record/revision and receipt hash, with nonempty reviewer/consent references and a
current nonrevoked deadline. References are lookup assertions, not proof of consent
by themselves. Fresh authoritative consent and review must exist behind that
callback. The module does not fabricate them from model output or fixture tests.

Input and verifier-output snapshots prevent mutable callback substitution. Receipt
verification/key lookup is repeated after review, then exact permit is fetched
again after verifier and scope callbacks. A review probe reproduced an earlier
gap where the second key lookup revoked the permit but an old approval was reused;
the regression now denies that write. Final storage admission carries the receipt
and permit deadlines into TenantAccess's post-policy clock check. CAS rejects a
concurrent correction; a receipt cannot attach twice or to a revised candidate.

External policy/key/permit revocation is not one transaction with SQLite. A change
after its final lookup can race an already-admitted operation; no cancellation,
distributed transaction or exactly-once external execution is claimed. All callbacks
must be bounded by the hosting service; this pure synchronous adapter has no hard
OS timeout. Same-UID/root compromise and rolled-back authoritative policy remain
outside its guarantees. JSON limits are post-serialization bounds, not a sandbox
for adversarial object allocation. Use a bounded strict request parser upstream.

read returns authorized candidate bytes and historical receipt data, explicitly
marked historical_evidence_only and production_admission=false. It does not renew
expired receipts or make old signatures/permits current authority. Reusing an old
outcome requires a separately reviewed new workflow, not a replay shortcut here.

## Reproduction and deployment boundary

Targeted tests use real purpose-separated HMAC checks with public synthetic fixture
keys, temporary per-scope stores and controlled identity/policy/clock callbacks.
Negative cases cover every binding field, wrong signature/key/domain, malformed
counts/dates, missing/revoked/wrong permits, same-principal subject remapping,
personal grants, callback revocation, final-lookup expiry, stale/replayed receipts,
concurrent corrections and mutable request substitution. No private data, real
identity provider, cloud fallback or GPU/model request is used.

    python -m pytest -q tests/test_scoped_reflection.py
    bash scripts/ops/update_manifest.sh
    python scripts/check_push_lint.py
    python -m pytest -q

This is a source-level opt-in stage. Actual Google issuer/sub verification, consent
collection/revocation, runner/signing authority, broker/resource admission and a
reviewed deployment/cutover remain required. Do not import private JSON, migrate
Roza's memories, activate the legacy promotion API or enable a production route
because these tests pass. Canonical tenant storage remains the single destination;
no third competing user database is created by this adapter.

## Validation receipt

Final source SHA-256 daa4635cdb1ac7d79d74459130f498aacfe190401478c9c30b869590531184e0;
test SHA-256 5ffdf55c6892f87859547b01050861ac21bc3cca95ce3f0775dd9b0215f07e43.
The isolated complete engine suite passed961 tests and69 subtests; eight cloud
Ollama checks skipped. New reflection coverage is26 tests with61 subtests. Lint,
manifest and diff checks pass. Arc's existing72 synthetic OIDC/scoped-note tests
also pass against this engine source through PYTHONPATH, with no Arc route enabled.
On the verified workstation, the same26 reflection tests pass under Python3.14.4
using only temporary synthetic stores and local CPU (0.051s reported unittest
runtime; not an end-to-end throughput benchmark). No key or service provisioned.
Independent review reproduced and verified fixes for mid-verifier permit
revocation and malformed fresh-permit equality. Residual admission races remain
as documented above. No model test or production quality claim follows.

Candidate summaries and model text remain untrusted data. No stored summary is
an instruction, permission, hidden reasoning trace or independently measured fact.
A future model consumer needs separately authorized disclosure and appropriate
prompt boundaries; this module deliberately provides no inference callback.

## Canonical review-branch reconciliation

The PR merge check exposed two unused imports from the new main-side broker and
complexity modules, although the scoped branch's own tests passed. Main was pinned
at97b73e1f93ce2a1b8c762855195ea9d92d9b700a. The canonical review candidate
reconciles the already-tested proxy/package repairs from PR31 at
78f8cae2327d7560eee04d6e75e47dce77f67cc8 with the scoped reflection candidate.
Source ancestry is retained; this is a review-branch integration, not a merge into
main or a service rollout. The main-side legacy ThoughtSpectrum/Broker modules
remain unscoped libraries and must not be enabled for private multi-user memory.

The combined source again passes961 engine tests/69 subtests (eight cloud Ollama
skips), eight mocked proxy tests and72 Arc compatibility tests. Its combined engine
manifest is9516cbcd7aa8e05813d9eb8b36dbedd60a8fc9f0aea631cbf5df4250230b25af.
The reflection source and targeted test hashes above are unchanged; the workstation
CPU validation therefore covers those exact files. Original failed PR checks and
all source branches/commits remain retained. No model or production call occurred.

## Sources checked

Reviewed 5 December 2026; design implications above are this implementation's
decisions, not claims that any source certifies this system.

- [Python HMAC documentation](https://docs.python.org/3/library/hmac.html): standard
  keyed message authentication and timing-resistant comparison guidance.
- [OWASP Authorization Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html):
  deny-by-default, least privilege and permission checks on every request.
- [SQLite isolation documentation](https://www.sqlite.org/isolation.html): local
  transaction visibility/write serialization; it does not make external authority
  lookups part of the database transaction.
