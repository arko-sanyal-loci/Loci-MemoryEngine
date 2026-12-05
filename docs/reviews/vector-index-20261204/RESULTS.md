# Derived vector index consistency and migration verification — 2026-12-04

Base PR21 `e97cdb4bf118c697051341656d1921a2adcf3339`. This stage adds an **opt-in consistency boundary**, atomic batch writes and a bounded read-only snapshot verifier. It does not claim live authentication, source ownership, producer truth or completed memory migration. No real workstation/private index was opened, relabelled, copied, re-embedded or cut over.

## Implemented boundary

`VectorIndexManifest` records exact application Identity(principal,workspace,work-or-personal scope), explicit local model tag, complete model digest, dimensions, query/document prefixes and input-scheme version; its canonical payload also fixes float32 storage/L2 distance. Identity must come from trusted server-side mapping and current authorization, never a client-selected profile/email label. Manifest metadata cannot prove a raw vector actually came from that encoder; the migration coordinator must verify the local embedding receipts.

`VectorStore(...,expected_index=manifest)` requires an absolute canonical path, service-owned0700parent, trusted ancestor ownership/write policy and no symlink ancestors; its file is service-owned,single-link0600. New files use exclusive no-follow creation. Existing unsafe permissions are rejected rather than silently chmodded. These checks are not a same-UID/root sandbox; the FD is checked then SQLite reopens by path. The trusted private-root policy and external access control remain necessary.

Owner/scope/model/digest/prefix/scheme/dimension mismatches reject. A guarded index cannot be opened by a legacy unbound handle; already-open legacy handles also recheck before add/query/count. Physical vec0 column/dimension/L2, chunk metadata and FTS5 schemas are checked before declaring a binding. Ordinary tables containing lookalike SQL strings, unrelated database tables and unrecognized empty index schemas cannot acquire a manifest. Populated legacy/unversioned or orphan retrieval data refuses auto-binding; no claim is made about ownership of unknown vectors. A recognized empty index may acquire a declared binding, which still does not authenticate its history or sources.

The constructor's check/empty-state/binding/schema work occurs under one write transaction. The manifest rejects UPDATE/DELETE/replacement collisions, including rowid aliases and both recursive-trigger modes. Same-UID/root schema modification is outside this SQLite guard. The shared legacy open_db helper sets WAL before manifest admission, so rejected opens promise preserved indexed content/schema, **not byte-identical files or no journaling side effects**.

## Atomicity and snapshot integrity

All parallel batch containers and vector rows are snapshotted; equal lengths, unique nonempty IDs, text/JSON metadata, dimensions and finite float32 values are validated/packed before writes. Dense, sparse and metadata updates share one transaction. Invalid later rows or SQLite failures cannot leave partial writes or later be accidentally committed by a subsequent valid call. Existing same-ID cache-upsert/heat behavior is preserved; the derived index is not the authoritative append-only memory history.

Query manifest verification shares the transaction that updates retrieval heat. A deferred read transaction may fail with SQLite busy-snapshot under a concurrent writer; rollback is safe, but availability/no-retry is not a guarantee. Public methods own their transactions; nested transactions via private _conn are unsupported. Current consent must be freshly checked by the real server, including any retry.

`verify_index(max_rows=...)` opens a read-only snapshot, checks binding, counts and one-to-one dense/metadata/sparse parity, duplicate mappings/sparse IDs, missing/orphan rows, text consistency, row types, JSON validity/nonfinite values and vector shape/finiteness. It does not reinforce heat or repair damaged rows. Over-limit verification returns incomplete/invalid, never a partial pass. Exceptions must also fail cutover closed. The row limit is not a CPU/time/byte bound for arbitrary damaged databases; the migration runner needs its own resource controls.

The content SHA256 is a length-delimited **exact representation** fingerprint including physical rowid maps, serialized metadata and float32 bytes, plus the declared manifest. It excludes heat/last_used. It is useful for matching a stable snapshot/backup/restore; it is not semantic equality across reordered rebuilds, new embedding prefixes, different numerical backends or re-embedding. Such rebuilds need canonical source/revision hashes and task-quality comparisons. An unbound legacy verify result is not private-user admission even if its three views are internally consistent.

## Validation

Isolated Python3.12 full suite: **550 passed,8 skipped,8 subtests passed**. Eight skips require Cloud-unavailable Ollama integration. Vector-focused tests: **60 passed**, including13existing cases and47new cases. Changed-file lint/diff checks passed; engine integrity manifest regenerated. No model/GPU calls or downloads were needed.

Synthetic cases cover exact binding roundtrips, owner/workspace/scope/digest/prefix/scheme mismatches, legacy-handle rejection, nonempty/orphan/unrelated database preservation, physical-schema impostors, permissions/links/ancestors, manifest SQL mutations, malformed batch validation, mixed update/insert rollback and later-write trap, read-only verifier stability, damaged-view detection, row-limit refusal and legacy many-to-one dense-mapping corruption. Independent REVIEW.md preserves the initial findings and their fixes. probe.py/synthetic-receipt.json reproduce a disposable3Dfixture; its synthetic encoder tag/digest are not an actual model-output claim.

## Canonical migration gates — not yet executed

1. Select canonical immutable source memories and reviewed ownership/consent mapping. Administrator release authority is separate from personal-data access. Do not infer Roza ownership from whatever remains after Arko's selection.
2. Preserve a consistent read-only original/backup and restore-test it. Source hashes/counts/revision IDs, consent epochs and expected exclusions become an authorized migration manifest. Unknown attribution stays pending; do not silently assign the old shared index to a new user.
3. Authorize each user's embedding/retrieval/export separately. Rebuild only eligible sources into a temporary **derived cache** in that user's trusted private root, with verified model digest, dimensions and correct query/document-prefix version. This cache is not a competing authoritative memory database or another live writer.
4. Verify complete bound three-view parity, canonical source/revision mapping, expected scope/exclusion counts and new task-quality/citation results. Exact backup/restore hashes do not replace semantic checks. Prefix/model changes cannot reuse unknown existing vectors.
5. Freeze writers, verify the final snapshot and atomically switch the authorized reader configuration. Retain the original read-only rollback checkpoint, retire old writers deliberately and test revocation/account-switch/cache/queue/export/backup isolation. A valid snapshot can become stale after another write.

Legacy rag.embeddings/rag.pipeline still use unprefixed/unbound APIs and shared paths. This feature leaves that compatibility mode available for legacy local callers; it is not enabled for a production multi-user service. Trusted OAuth/current-consent wiring and the actual canonical migration are still release blockers.
