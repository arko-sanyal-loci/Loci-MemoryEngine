# Corpus review exporter — opt-in stage

The legacy corpus has `documents`, `sources`, `chunks`, `logical_links` and
`imports`, whereas the old cold-store reader selects `memory_item`. Changing a
database path cannot reconcile those schemas. `loci_engine.corpus_review_export`
adds a bounded review step before the existing ReviewedImporter; it does not wire
the corpus into chat, infer owners, create a third live memory store or import data.

`export_snapshot(image, expected_sha256, authorize_review=..., clock=...)` consumes
immutable bytes from an already preserved, trusted snapshot. It opens no source
path and uses a separate in-memory SQLite connection, closed before returning.
The caller's preservation process must already have permission to acquire these
bytes. This adapter cannot revoke or secure bytes already held by that caller.

A trusted callback must return a current exact `ReviewExportPermit` for the entire
snapshot, including reviewer and consent references. The provisioning process must
verify actual review/export authority for every affected owner. This callback is
not an HTTP input or a consent collector; references are assertions, not proof.
Administrator status, filenames, legacy scopes, note get/put grants and model
inferences do not create review authority. The callback is called initially, before
each base table and finally after canonical serialization; changed references,
revocation, expired/nonfinite permits and unavailable authority cannot return a
partial artifact. External authority may change after admission, and already
admitted CPU work or previously acquired source bytes cannot be recalled.

## Supported input and preservation

The optional adapter requires Python 3.11+ builds with SQLite deserialize/setlimit
support. Unsupported builds reject the call; normal engine imports do not depend
on these methods. Only bounded, whole-page, rollback-journal-format images with a
matching physical SHA-256 are accepted. WAL-format images are rejected. Preserve
live WAL data using a separately verified SQLite online backup first; do not flip
a live source's journal mode just to satisfy this parser. A header and hash identify
bytes, not completeness, source truth or authorization.

The five regular base tables require exact columns, without generated/hidden
columns. Unknown tables, views, triggers and explicit indexes are rejected. The
documented six FTS tables may be present as a complete group; their contents are
not exported or used for retrieval. Original snapshot bytes retain derived FTS
artifacts. SQLite quick_check may initialize/read the known FTS5 group internally;
its required shadow-table reads, count function and data-version check are allowed
only in the schema-check authorizer, not the base-record extraction authorizer.
Quick_check tests structural consistency, not retrieval relevance or production
recovery. Extension loading is disabled when available, trusted schema
is off, reads are query-only and temporary storage is in memory. Restricted
authorizers allow only metadata checks and fixed base-table extraction queries.
Logical-link target databases are never opened or followed.

Input is capped at 8 MiB, encoded output at 16 MiB, individual body text at 1 MiB,
and total rows at 2,048, with smaller table limits. Rows stream through actual
integer/text validation and encoded-size accounting; no source contents are logged.
SQLite progress callbacks and Python checkpoints enforce an elapsed work budget.
These checks are not an OS sandbox or hard memory/time guarantee: deserialization,
serialization, SQLite allocation and trusted callbacks are not preempted by every
progress checkpoint. Use a separately constrained worker for hostile-file handling.

The supported builder hashes document UTF-8 text, source URI text and
`document_hash:ordinal` for chunk IDs. Its chunks are consecutive 1,800-character
slices. The exporter verifies these digests, exact chunk bodies/coverage, duplicate
coordinates and source/document/link references. It preserves source timestamps,
scope labels and import history as untrusted strings/metadata, rather than promoting
them into authenticated identity, current consent or event-time claims. Documents
without a current source alias remain in the review export; no history is silently
dropped and no missing attribution is manufactured.

## Separate review and import

The returned artifact has format `loci.corpus-review-export.v1` and
`review_status: pending`. No approved packet is constructed automatically. Retain
the exact `canonical(artifact).encode()` bytes and compute their SHA-256; this is
the JSON source digest used with pointers such as `/tables/chunks/0/body`. It is
different from the artifact's `source_snapshot_sha256`, which identifies the
preserved SQLite image. A caller changing whitespace or content must retain and
hash the actual selected source representation rather than substitute another hash.

An independent review then selects eligible claims, exact owner/workspace/scope,
review/consent references, explicit observed time and correction parent. The
existing ReviewedImporter still requires its own exact current ImportPermit and
canonical TenantAccess import/history/get/put authority. A review-export permit
does not satisfy those checks, and an import permit does not authorize this export.
Replay, corrections and revocation continue through the existing canonical store.
No real private source was exported or imported by the implementation tests.

## Validation

Local Python 3.12: 68 focused cases pass; the full engine suite passes 935 tests
and eight subtests, with eight cloud-runner Ollama checks skipped. Lint, tree
manifest and diff checks pass. Synthetic coverage includes deterministic Unicode
chunk reconstruction, exact-image permits, changing/expired authority, malformed
headers/schema/types/digests/references, hidden columns, row/encoded-byte bounds,
real FTS5 compatibility and separately reviewed import/replay/isolation/revocation.
Independent review/probes also accepted a real FTS5 group and rejected a counterfeit
group. These results are storage/parser evidence, not GPU quality or a live migration.

```
python -m pytest tests/test_corpus_review_export.py -q
python -m pytest -q
```
