# Opt-in vector-index manifest and atomic ingestion — review plan

2026-12-04. Read-only design audit of existing `loci_engine/vectors.py`, `rag/embeddings.py`, `rag/pipeline.py` and `loci_engine/db.py`; root's isolated candidate starts from `e97cdb4`. This is an acceptance plan, not a claim the planned changes already pass. No private index, model, live database, inference or service was accessed or changed.

## Existing failure mechanisms

- [vectors.py](../loci-forecast-uncertainty/loci_engine/vectors.py) `add()` iterates `zip(ids,embeddings,texts,metadatas)`, silently dropping unmatched trailing values. Each iteration mutates metadata before float32 packing/vector/FTS work can fail. There is no exception rollback. Earlier pending writes can remain visible on the same connection and be committed by a later successful operation. Re-adding an ID updates its text/vector/FTS but preserves heat.
- Constructor uses `executescript`, which can implicitly commit, and performs schema/column upgrades without a declared index identity/model/dimension scheme. `CREATE VIRTUAL TABLE IF NOT EXISTS` does not validate the dimension of an already existing vector table.
- `query()` is a write operation: returned chunks' heat and last-used time are updated. A manifest check outside that operation's transaction does not establish an atomic consistency boundary.
- [embeddings.py](../loci-forecast-uncertainty/rag/embeddings.py) reads a configurable model tag and sends unprefixed legacy embedding prompts. It does not pin/verify a digest, task-prefix scheme or expected dimension. [pipeline.py](../loci-forecast-uncertainty/rag/pipeline.py) opens VectorStore without an expected manifest and calls the same embedding function for documents and queries. A new opt-in guard does not automatically migrate or secure that existing path.
- [db.py](../loci-forecast-uncertainty/loci_engine/db.py) creates directories and switches to WAL before returning the connection. Consequently, a failed manifest open may still have filesystem/journal-mode side effects even if it performs no schema/data mutation. Do not promise byte-identical files or no WAL creation unless that helper behavior is changed intentionally.

## Manifest contract and initialization cases

The manifest should carry exact `Identity(principal,workspace,scope)`, declared model tag plus64-hex digest, positive finite integer dimension, query/document prefix strings and explicit scheme version. Canonical JSON must be deterministic, reject extra/ambiguous fields and preserve exact scope/prefix/digest semantics. Model identity metadata is consistency/provenance supplied by a trusted caller—not proof that a tag currently resolves to the digest or that supplied vectors used the declared prefixes.

Required disposable-file cases:

1. New/empty file: bind an explicitly supplied manifest atomically with all retrieval schema creation. Reopening with exact matching manifest succeeds.
2. Manifest mismatch in each individual field: reject before schema migration, row mutation or heat update; close/rollback on failure. Wrong scope/principal/workspace is rejected even if vector dimensions match.
3. Guarded index opened without expected manifest: reject. Opt-in binding must not be bypassed by the legacy constructor signature.
4. Existing nonempty unversioned index: refuse automatic binding/relabeling, even with matching apparent dimension. It needs verified rebuild/migration, not a newly asserted provenance label.
5. “Empty” must account for all views: orphan vectors, FTS rows or metadata rows make an index nonempty/inconsistent. Check unknown nonempty database tables as an explicit policy too; do not silently turn another application's database into a new vector store.
6. Existing empty compatible legacy schema: allow binding only under the declared policy, after checking actual dimension/schema. An empty table alone does not establish compatible virtual-table dimension.
7. Existing guarded manifest with incompatible actual vec0 dimension/schema or missing views: fail closed rather than claiming manifest equality proves physical consistency. Detect corrupt/multiple manifest rows and invalid/noncanonical payloads explicitly.
8. Two constructors race to initialize one empty file with different manifests: `BEGIN IMMEDIATE` serializes the decision; exactly one binding succeeds, the other observes mismatch and leaves the first untouched. Matching concurrent constructors should not generate duplicate manifests.
9. Extension-load, schema-create or column-upgrade failure: close connection and roll back all DDL/manifest work; disable extension loading in a finally/close path. Use individual transactional statements, not executescript's implicit commits.

An immutable singleton manifest needs UPDATE/DELETE rejection and a BEFORE INSERT collision guard covering every unique key, so `INSERT OR REPLACE`, `REPLACE`, UPSERT and rowid aliases cannot rewrite its binding with `recursive_triggers=OFF`. Test both recursive-trigger modes. This is not protection from root/same-UID schema replacement or an adversary rewriting all files.

## Every-operation guard and race cases

Manifest checks must occur inside the same transaction as `add()` and `query()` work, not only at construction or before acquiring a lock. Query's consistency snapshot and heat updates should be all-or-nothing. An external current-consent check remains a distinct trusted admission boundary; a manifest cannot provide atomic revocation across a separate policy service.

Test an index handle opened correctly, then a second test connection changes/damages the manifest after deliberately removing its trigger guard (simulated legacy/corrupt state). Subsequent add/query must reject with unchanged chunk tables/heat; the original manifest must not be silently restored. If `count()` or other data-enumeration helpers do not recheck, document that restricted contract or extend checks consistently. Avoid claiming a general access-control boundary from only add/query validation.

Keep transaction ownership explicit. Calling add/query while the connection already has an unrelated pending transaction should reject or use a clearly defined savepoint; it must not commit a caller's unrelated transaction. A successful batch should release its lock; every exception should leave no transaction open. Busy/locked failures should preserve original content and expose the error without automatic retries that might duplicate effects.

## Atomic add acceptance matrix

Prevalidate and **snapshot** the entire request before any write: equal parallel-array lengths; unique nonempty string IDs; valid text; metadata object serialized to immutable JSON with nonfinite values rejected; exact-dimension vectors packed to immutable float32 bytes. Snapshotting prevents caller mutation between validation and persistence.

- Unequal arrays of every position, duplicate IDs, invalid metadata in a later row, unsupported JSON values, nonfinite nested values and bad text/ID encoding: zero writes, including earlier valid rows.
- Vector bool/string/nested values, NaN/infinity, wrong dimension, finite float64 values that overflow float32 and oversized dimensions: explicit error before mutation. Decide/document zero-vector behavior; finite shape validation does not establish semantic relevance or usable cosine geometry.
- Validate actual float32 representation, not only finite Python floats. Finite vectors can still produce overflowing distance arithmetic in a backend; query output validation/limits need a stated contract rather than a claim this guard proves numerical ranking quality.
- JSON object keys should avoid ambiguous coercion (e.g. integer1 versus string"1"). Canonical identity/manifest metadata must never derive authority from arbitrary chunk metadata.
- Insert a valid first row and force a later SQL failure with a disposable test trigger/constraint. Assert all three views and mapping rows match the before snapshot and no transaction remains open. Run a later successful add and verify it does not accidentally commit fragments from the failed batch.
- Mix an update of an existing chunk and new insert before the forced failure: original text/metadata/vector/FTS/heat must all survive unchanged.
- Successful replacement retains accumulated heat/last-used according to existing compatibility contract, updates exactly one vector and FTS row, and preserves rowid mapping. Existing IDs are upserts; duplicate IDs within one request are rejected rather than arbitrarily last-wins.
- Empty batch behavior should be explicit and still honor manifest checks. No partial ingestion success may be reported from a mismatched or malformed request.

## Query validation and compatibility

Validate query embedding dimension/f32 finiteness, bounded positive integer top_k and optional query-text type before heat updates. Wrong expected manifest/dimension must not leak rows or reinforce heat. Preserve safe FTS quoting and deterministic RRF tie handling. Query result metadata parse/schema failures must roll back any heat updates already performed earlier in the loop.

Legacy unbound API compatibility should be tested separately: existing valid add/query/count behavior continues when no guarded binding exists; old column upgrades remain transactional. Compatibility does not require preserving silent zip truncation, malformed-vector acceptance or partial commits. Document these intentional validation changes.

The plain SQLite path and Identity manifest do not establish filesystem isolation, safe parent/symlink ownership, restrictive permissions or OAuth identity. TenantStore has separate stronger path/identity primitives; callers must not assume those properties automatically transfer to VectorStore. This feature must not create an unrestricted third authoritative memory database.

## Migration and embedding integration boundary

The manifest is a declared scheme guard, not a re-embedding worker. Existing unprefixed embeddings cannot be labeled as `search_document:`/`search_query:` merely because the model tag/dimension match. The raw-vector add/query API also cannot independently prove that each supplied vector came from the declared model/prefix; a trusted pinned embedding adapter must establish that provenance.

A future authorized migration should derive one shadow index from eligible canonical originals in the exact recipient scope, record original-source/vector mapping and counts/hashes, test query/document prefix pairing and model digest/dimension, verify retrieval/permission negatives, then perform an explicit controlled cutover. Preserve the old index read-only for rollback and retire old writers; a shadow derived index is not another independent memory authority. No private originals, ownership inference or real re-embedding is authorized by this design review.

Before live use, wire trusted TenantAccess/current operation-specific consent to vector admission, query, caches, exports and workers. Scope equality alone cannot prevent an already authorized-looking request from reading another user's data if the caller supplies forged labels or bypasses that trusted policy layer. No model similarity, manifest hash, confidence score, gratitude or staging heat grants permission.

## Review outcome

The planned opt-in consistency guard and atomic batch correction address real code defects without requiring model/GPU work. The highest-priority tests are failed-constructor rollback, every unique manifest collision including REPLACE, nonempty-unversioned refusal across all views, per-operation mismatch with no heat changes, and mixed-update/insert SQL rollback. Keep the feature explicitly staged until final pinned-source combined tests and a separate authorized canonical migration exist.
