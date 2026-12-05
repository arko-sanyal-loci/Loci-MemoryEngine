# Scoped current-fact bundle contract — 5 December 2026

The failed public Nomic study removed supporting evidence in 27 of its 29 lost
baseline successes. A separate CPU probe found that legacy CARD's update mode
groups by partition plus `entity_id`: three attributes sharing an entity ID can
collapse to one. This does not prove private records were lost; historically that
identifier may have meant a fact key. Neither result licenses private ingestion.

## Opt-in source change

`loci_engine/scoped_fact_recall.py` defines an explicit current-fact reader over
canonical `TenantAccess`. It is not wired into CARD, Arc, a model dispatcher or a
service. The legacy ranker's behavior is unchanged while callers migrate toward
an explicit contract. No new database, table, vector index, cache, write API,
history scan, endpoint, policy provider or model call is added.

Identity has separate meanings:

| Identity | Meaning |
|---|---|
| Verified issuer/subject | Current authenticated login, pinned throughout a read |
| Principal/workspace/scope | Exact current TenantAccess partition, freshly checked on each read |
| Entity ID | Exact application identity of the subject of the claim; never an access grant |
| Attribute ID | One fact slot about that entity; offset, gain and interval are distinct |
| Record ID | `fact-v1:` plus SHA256 of canonical JSON `[entity_id, attribute_id]` |
| Revision ID + content hash | Checked current canonical storage revision and exact bytes |

There is no case folding, alias merge, email inference, owner selection, timestamp
winner or similarity-based revision selection. Labels must be bounded exact UTF8
strings; requests contain 1–16 distinct attributes. The derived record ID lives
inside the existing principal/workspace/work-or-personal partition. Identical
entity/attribute labels in two users' stores do not share a database or permission.

Each current record's value has exactly these JSON fields:

```json
{"schema":"loci.fact.v1","entity_id":"instrument-X","attribute_id":"offset","state":"asserted","text":"26 mV"}
```

`asserted` is a stored claim, not a truth attestation. Its text must be nonempty
and at most 8192 UTF8 bytes. Explicit `conflicted` and `withdrawn` states require
null text and make that fact unavailable for a complete bundle. Withdrawal is an
appended state; originals remain in the canonical revision history. The helper
does not decide whether a claim is true, detect arbitrary semantic contradictions,
promote reflections, resolve conflicts or authorize a writer. Writers/reviewed
migrations must use existing exact `put` grants and compare-and-swap parents.

Stored key/schema/entity/attribute/hash/revision are checked; duplicate JSON keys,
unknown fields, invalid states and malformed current values fail. It never falls
back to an older version because the current one is unavailable or too large.
All requested attributes must have current asserted records. Missing/conflicted/
withdrawn facts, insufficient note allocation or token overflow produce no context
or citations for a complete request; invalid or changing evidence raises denial.

## Admission order and limits

1. Freeze exact requested labels/order and pin verified issuer/subject.
2. Obtain the current `get` authorization and exact partition through TenantAccess.
3. Read each internally derived record ID with fresh authorization and expected
   partition; validate its current revision envelope and content hash.
4. Render the complete JSON bundle, including citation record/revision/content
   hashes, and enforce a byte cap before invoking the trusted local tokenizer.
5. Require a strict nonbool, bounded nonnegative token count. Equality with the
   allocation is allowed; overflow does not truncate or drop required fields.
6. After tokenization, reread every current reference with fresh authorization,
   rejecting changes, then recheck the current authorized identity.

The mandatory tokenizer and its declared reference are trusted server-owned
dependencies. A declared reference is not independent proof of tokenizer identity.
The count applies to the exact returned `context_text`, not the caller's whole
chat template, other prompts or reserved output. Runtime admission still needs
the exact model tokenizer and a separately bounded complete request.

Final rereads are optimistic validation, not a transaction spanning all records,
Google, external consent and future model disclosure. They reject changes observed
during preparation, including mutations/revocation inside a tokenizer callback;
another writer or policy change after the last check can still race delivery.
There is no persistent rollback protection, cancellation of already disclosed
text, signer provisioning, cross-process queue fencing, or same-UID/root isolation.
Downstream model/tool use needs fresh current authorization and resource admission.

## Validation and rollout boundary

Validation uses synthetic users, temporary stores and local callbacks only.
Boundary tests cover separate attributes under one entity, current corrections,
user/workspace/personal separation, missing/conflicted/malformed evidence,
token/citation/UTF8 accounting, revocation and revision changes during preparation.
The new reader has 11 focused tests / 18 subtests. Full engine validation passes
990 tests / 110 subtests, with eight cloud Ollama-dependent skips; Arc's 72 scoped
note/login compatibility checks pass against this candidate. Independent review
reproduced separate same-entity facts, denial after a conflicted correction during
tokenization, empty bundles for stable conflicts, and revocation denial. All
fixtures are synthetic; no real credentials, private stores or model calls occur.
Exact published revisions and CI results are recorded with the final checkpoint.

The original 128-call study, its failed gate and all exposed fixture results remain
unchanged. This contract does not establish improved Nomic relevance or answer
quality. Fresh independently frozen quality evaluation, real Google issuer/sub
mapping and revocable consent, scoped vector migration and durable private dispatch
remain required. No private records were read, rewritten, imported or deleted.

Canonical storage and authorization behavior follow the existing TenantAccess /
TenantStore contract. Primary platform references: [SQLite transactions](https://www.sqlite.org/lang_transaction.html)
and [Python JSON parsing](https://docs.python.org/3/library/json.html). These
describe platform behavior, not an atomicity guarantee for this multi-service design.
