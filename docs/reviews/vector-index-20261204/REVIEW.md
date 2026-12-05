# Read-only final review — vector manifest consistency and atomic batches

2026-12-04. Reviewed current `vector_manifest.py`, `vectors.py` and synthetic `test_vector_manifest.py` in root's isolated candidate. Root initially reported43 targeted tests, then51 passing after review corrections, including13 legacy vector tests; this reviewer inspected those corrections but did not independently rerun the suite. No private index/database, model call, inference or service was accessed. This is consistency/provenance review, not an authorization certification.

## Positive findings

- Exact immutable canonical identity/model/digest/dimension/prefix/scheme declaration; guard mode cannot be silently opened by a legacy handle, and a pre-existing legacy handle sees a later binding on its next add/query/count.
- Initialization takes a write lock before checking provenance, physical dimension/metric and index emptiness; individual DDL statements avoid executescript's implicit commit. Failure path rolls back and closes; extension loading is disabled in its finally block. New files are0600; unsafe existing file permissions are rejected without chmod.
- Manifest UPDATE/DELETE and all INSERT attempts after the singleton exists are rejected, covering replacement conflict behavior and rowid aliases. Both recursive-trigger modes have regression coverage. This is not protection from root/same-UID schema rewrites.
- Parallel batch lengths, unique IDs, f32-compatible finite embeddings and JSON metadata are validated/prepacked before transaction writes. Actual writes across metadata/vector/FTS use one transaction; tests cover mixed existing-update/new-insert failure and the later-successful-commit trap. No silent zip truncation remains in normal single-caller use.
- Query and count check the manifest in a transaction. Query heat writes occur within the same snapshot/commit scope as retrieval. Guard mismatch is tested to leave data/heat unchanged and release the transaction.
- Index identity does not masquerade as source ownership, verified login, consent or correctness. Legacy embed/pipeline remains separate and no existing index migration or live private-data admission is performed.

## Initial review findings — resolved in latest inspected tree

### 1. Physical schema identity — resolved

The reviewed initial constructor searches stored SQL for `embedding float[N]` and distance_metric text, without requiring that `vec_chunks` is actually a virtual table using module `vec0`. For example an empty ordinary table whose definition contains a default string `'embedding float[3]'` can match that regex. Its existence makes CREATE VIRTUAL TABLE IF NOT EXISTS a no-op, so it could acquire a false manifest despite having the wrong physical representation. Require actual expected virtual-module declaration/column shape, not a token found in unrelated SQL or a default/comment. Add a disposable ordinary-table regression and verify manifest/schema rollback.

**Resolution inspected:** constructor now requires CREATE VIRTUAL TABLE USING vec0, exact visible rowid/embedding columns, declared dimension and L2 metric. Guarded metadata requires recognized base columns/types, chunk-ID primary key and rowid-map uniqueness; sparse view requires actual FTS5 with the supported chunk_id UNINDEXED/text declaration. New ordinary-table and incompatible-empty-table fixtures cover the reported paths. The prior substring-only blocker is resolved; schema recognition remains intentionally bounded rather than a complete data-integrity audit.

### 2. Unrelated database auto-initialization — resolved

The initial emptiness check examines only chunk_meta,vec_chunks,fts_chunks. A service-owned0600 SQLite file containing a nonempty unrelated user table and none of these views can therefore receive a manifest and new vector tables. This can modify the wrong important file even though it does not delete its existing rows. Reject unrelated nonempty user tables (with a deliberate policy for known virtual-table shadows and SQLite internals), or explicitly narrow the API/claim and require an independently checked index-only file. Add a wrong-database fixture; do not call such a database “empty”.

**Resolution inspected:** guarded mode now rejects any unrelated user table, empty or populated, before manifest/view DDL. It permits only the explicit supported index tables/shadows and SQLite internal tables. Both unrelated-empty and unrelated-populated fixtures are present. The wrong-database blocker is resolved; future sqlite-vec shadow-layout changes may require an explicit compatibility update rather than silent acceptance.

### 3. Untrusted ancestor replacement window — narrowed to the stated boundary

The guarded path helper checks symlink ancestors and a no-follow fd's owner/mode/link count, then closes that fd before SQLite reopens the path. A hostile writer to a parent directory could replace an ancestor/name between those steps. This is not limited to an attacker sharing the service UID if an ancestor is writable/owned by another untrusted account. Require a trusted private index root/ancestor ownership and write policy, or explicitly document the broader TOCTOU boundary. No same-UID sandbox is claimed or expected; the issue is avoiding stronger cross-user filesystem claims than the path policy provides.

**Resolution inspected:** immediate parent must now be service-owned0700; each existing ancestor must be root/service-owned and non-group/world-writable unless using the accepted trusted sticky-directory policy, with no symlink ancestors. File remains service-owned single-link0600 and opened no-follow. Thus another ordinary untrusted UID is no longer assumed unable to change an otherwise uncontrolled parent. Remaining replacement by root/same UID is an explicit non-sandbox boundary. New parent/ancestor fixtures reject unsafe modes without chmod of existing files.

## Lower-priority precision and integration notes

- **Input-container finding resolved:** top-level parallel arrays and each vector are tuple-snapshotted before length/f32 validation. Blobs and serialized metadata are prepared before writes. Python objects and mutable metadata still belong to trusted callers; this is not a remote authorization boundary or a guarantee of a single instantaneous snapshot across arbitrarily mutating threads.
- Query uses deferred BEGIN. It is consistent and rolls back safely, but a concurrent writer may cause SQLITE_BUSY_SNAPSHOT when heat updates upgrade the read snapshot. Do not claim uninterrupted concurrent query availability; retry belongs to an explicit bounded caller path that rechecks authorization.
- add/query/count cannot safely nest within an unrelated pending `_conn` transaction: failed BEGIN under the context manager rolls it back. `_conn` is private, so document that direct connection use/nested transaction ownership is unsupported rather than presenting savepoint semantics.
- `open_db` still creates directories/sets WAL before manifest mismatch detection. The advertised no-schema/data-mutation property is reasonable; byte-identical-file/no-WAL-side-effect claims are not.
- JSON `allow_nan=False` rejects nonfinite metadata values, but numeric/non-string keys can coerce to strings and collide. If canonical receipt metadata depends on unique keys, validate string keys explicitly rather than treating arbitrary JSON metadata as provenance authority. Text/ID Unicode encoding errors can still occur at binding time; the transaction should roll back even when prevalidation did not anticipate them.
- Finite f32 vectors do not prove valid semantic geometry, model origin, compatible task prefixes, normalization, finite backend distances at extreme magnitudes or useful retrieval. The model-name “cloud” rejection is a local naming convention, not a cryptographic/backend guarantee. A trusted embedding adapter must verify the actual pinned runtime receipt and supply the declared scheme.
- Physical/index consistency is not a full corruption audit: metadata↔vector↔FTS correspondence and future recovery of missing views require separate integrity/rebuild policy. A matching canonical string alone is not evidence all stored source claims are owned or truthful.

## Additional tests to retain in the final evidence

Beyond the reported51, useful remaining negatives include failed constructor after some DDL (assert no partial manifest/schema and closed handle), simultaneous matching/different-manifest constructors, query metadata-parse failure after an earlier heat update (rollback all heat), orphan dense/meta views, invalid query dimensions/top_k, and no privilege broadening on a matching manifest. Add only where not already covered elsewhere; these are missing assurance cases, not claims of reproduced failures.

## Release boundary

Legacy valid unbound behavior can remain compatible while malformed batches now fail clearly. Binding an empty index is not migration. Existing unprefixed indexes need an explicit authorized, source-mapped shadow rebuild and controlled cutover; a derived shadow index is not another authoritative memory database. Current TenantAccess/consent must still govern input selection, query admission, worker/cache/output/export boundaries. No manifest, heat, gratitude or confidence score can grant access.

Review outcome: the earlier physical-schema and wrong-database blockers are resolved in the latest inspected tree; trusted path/input ownership claims are now appropriately bounded. No remaining reproduced blocker was found for the documented opt-in consistency/atomicity scope. Record final source/manifest/combined checks before publishing, and retain the remaining integrity/availability/producer-truth/authorization/migration limitations. No real database or index has been migrated or production admission certified by this review.

## Added bounded snapshot verification — follow-up review

Latest candidate adds `verify_index(max_rows=100000)`: a manifest-checked read transaction, complete row counts in all three views, explicit incomplete/invalid result when a view exceeds the cap, missing/orphan/sparse-duplicate/text-parity checks, JSON object/nonfinite validation, f32 validation and a length-delimited hash that excludes heat/last_used. Source inspection confirms no heat updates or repairs inside this method. The earlier statement that no parity verifier exists is superseded by this new method; it still does not prove producer truth, ownership, consent or safe live cutover.

One parity issue was reported for correction: the initial method records counts but does not require equality or reject repeated metadata rowid_map values in a damaged legacy/unbound schema. Two distinct metadata chunk IDs can map to one dense row while each has a matching sparse row; counts2/1/2 then have no missing/orphan/sparse-duplicate errors under the shown SQL, so the initial validity expression can returnTrue. Guarded metadata uniqueness prevents ordinary creation in the new guarded schema, but the public verifier also operates in legacy mode and is supposed to identify damaged structure. Add an explicit count-mismatch/one-to-one mapping failure and regression before calling the parity check complete. This is a source-level counterexample, not a private-data observation.

**Resolution inspected:** latest verifier explicitly checks equality of all three counts and `duplicate_dense_mapping`, and the damaged legacy2/1/2 fixture now asserts `valid=False` with both errors. Added invalid-row checking also rejects text/BLOB type anomalies instead of silently treating them as verified text. Root reports that regression passed; full combined results are being collected separately. The reported parity blocker is resolved. No additional feature extension is requested by this review.

Hash interpretation: rowid_map, dense row IDs, raw metadata JSON and the declared manifest are hashed. The receipt therefore identifies the exact stored representation (excluding heat), useful for consistent backup/restore, but does not establish semantic equivalence across changed insertion order, JSON reserialization, prefix/model re-embedding or a new derived index. Migration must compare the appropriate source/document mapping and expected scheme, not demand that every old/new index hash match.

Bounds and failure interpretation: max_rows bounds view cardinality, not SQL join walltime, a single text/JSON/blob size, recursion depth or total CPU. Deep malformed metadata can raise RecursionError rather than return an invalid_metadata count; this remains a fail-closed exception, never a successful verification. The caller must reject incomplete receipts and exceptions and retain the original damaged index for reviewed recovery. A snapshot receipt says nothing about writes committed after it; canonical cutover still needs frozen/controlled writers and source-receipt verification.


Final follow-up verdict: the inspected constructor, atomic batch and parity counterexamples are resolved. No remaining reproduced blocker was found within the documented opt-in consistency/snapshot-verification scope. This is not semantic equivalence, calibrated retrieval quality, a live migration, current consent or authorization. Final source hashes/manifest and combined test receipt remain root's publication responsibility.
