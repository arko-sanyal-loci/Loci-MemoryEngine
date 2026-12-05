# Recipient-scoped received-value view — 2026-12-04

`loci_engine.gratitude.ReceivedValueView` is an opt-in logical read of selected
current receipts through existing `TenantAccess`. It creates no new database,
receipt writer, import pipeline, embeddings, allocation or messaging integration.
TenantStore reads can initialize absent stores; this is not a filesystem read-only
API or an OS sandbox. Trusted adapters and live OAuth/policy services remain to be
wired. The tested review/identity callbacks are synthetic fixtures, not real-world
verification of benefit, authorship or consent.

## Admission contract

The application installs trusted policy/review callbacks as constructor dependencies.
The caller supplies credentials, workspace, scope and 1–100 explicit record IDs;
there is no caller-selected owner or `verified=True`. Current exact `gratitude`
and `get` grants are required. The owner is derived by TenantAccess's verified
issuer/subject mapping. Record recipient bindings must match exactly.

`GratitudePolicy` binds the exact identity, explicit category/unit weights, policy
revision and expiry. `BenefitPermit` binds identity, record ID, exact raw-content
SHA256, policy revision, reviewer/consent references and expiry/revocation. The
server-owned reviewer must independently check actual outcome, recipient-approved
valuation/acknowledgment, canonical benefit/task/outcome identity, source attribution
and current consent. A typed callback result or a hash is not proof of these facts;
an application with permissive callbacks remains insecure. This module cannot
infer human identity from conversation or establish independence of evidence roles.

Policy, permit, current content and membership are rechecked after initial reads;
changed, revoked, expired or inconsistent evidence aborts without partial output.
These checks are not a distributed transaction, cannot guarantee a cross-record
snapshot or cancel access after final admission, and cannot defeat a malicious
same-UID process. Output is private to the admitted user; it must not be shared or
cached beyond the same authorization/consent boundary by downstream callers.

## Meaning and arithmetic

Schema1 receipts contain recipient, canonical benefit/contribution/task/outcome
references, acknowledgment/provenance, occurred/observed times, category,
quantitative dimensions, attributed contributor/role shares and qualitative
recognition. New genuinely incremental value needs a distinct reviewed outcome.
Within one selected view, identical benefit copies count once; conflicting copies
or repeated task/outcome under different benefit IDs fail pending reconciliation.
This is view deduplication, not cross-store ingestion uniqueness or proof that a
reviewer recognized every alias. Correct canonical IDs remain a reviewer obligation.

Each dimension computes `quantity * explicit recipient weight * contributor share`.
Unattributed remainder stays visible. Units, categories and roles remain separate;
no universal human-worth score, factual-confidence change or repayment obligation
is created. Missing weights fail, rather than infer prestige or profile preferences.
Qualitative benefit remains representable without fabricated numeric measurement.

Inputs use nonnegative bounded decimal strings (up to12 integer and12 fractional
digits), no exponent/NaN/float coercion, and jointly conserved attribution <=1.
An independent Decimal context with precision100 and explicit exponent/trap settings prevents ambient rounding or overflow from admitting excessive
shares. Unknown/interval quantities are not coerced to point values: use qualitative
acknowledgment or wait for an explicitly reviewed measurement. Interval arithmetic
and opportunity/voluntary-return planning remain future work.

Repeated reads do not write receipts, alter weights or mint new value. Output
includes `complete_history=False`: the chosen records do not establish that all
received value has been found. It is a source-grounded starting view, not the final
comprehensive gratitude history. It does not authorize access to contributors'
private profiles. Legacy B7 values are not automatically converted into receipts.

## Validation

On main00af56e9c4961c03950761ad58ad170691bcaac5:538 tests passed,8 cloud-runner
Ollama tests skipped,8 subtests passed;35 new synthetic gratitude cases. Lint and
engine manifest passed. Coverage includes exact grants, permit hashes, revocation,
policy changes, content correction, duplicate/conflicting outcomes, unit separation,
conservation, qualitative benefit, missing policy, timestamps and invalid numeric
shapes. Independent review found the ambient-precision and contribution-alias gaps;
these and inherited Decimal exponent settings have regression tests. No GPU inference is needed for deterministic receipt
arithmetic and no private history was used.

Remaining integration: reviewed ingestion/migration into the canonical store,
authoritative evidence and policy callback implementations, stable canonical IDs,
UI/retention/cache/export boundaries, offline continuity and consent wiring, then
safe optional value-return suggestions. Existing B7 allocator remains untouched and
must not consume these totals as unbounded resource claims.

## ReviewedImporter envelope compatibility follow-up

The view also accepts the exact canonical claim envelope already emitted by
`ReviewedImporter`, with a serialized schema1 receipt in `text`. The original
plan validator checks the envelope fields; its derived source-hash/JSON-pointer
record ID must match the actual selected record. Outer and inner recipient
bindings must match the authenticated identity; outer event/observation times
are checked for chronology and future evidence. No new writer or database is
introduced. Generic imported prose is not automatically converted to a benefit.

The BenefitPermit and final content check bind the SHA256 of the **whole stored
envelope**, including source anchor, original review/consent references and receipt
text. The view retains those source metadata in `reviewed_source`. Import review
references remain historical provenance, not current authorization. A fresh exact
BenefitPermit still independently approves benefit/outcome/valuation and current
consent; reconstructing a packet for structural validation does not grant approval.
Revoked views fail without deleting canonical originals.

Integration tests invoke the actual ReviewedImporter and TenantAccess with
synthetic trusted callbacks. They cover import/replay, explicit-parent correction
with append-only originals, failed benefit review after successful import, source
anchor and owner tampering, bad chronology/text, duplicate raw/enveloped receipts
and revocation. This establishes format compatibility, not live migration,
provider authentication, complete evidence verification or a populated profile.

Follow-up combined validation:637 tests passed,8 cloud-runner Ollama tests skipped,
8 subtests passed;44 focused gratitude/import cases passed. Lint and manifest passed.
No private records or external model inference were used.
