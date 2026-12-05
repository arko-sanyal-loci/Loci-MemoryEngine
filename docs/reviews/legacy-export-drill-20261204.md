# Synthetic legacy export and restore drill — 4 December 2026

The workstation inventory found a legacy `memory_item`/`goal_state`/`goal_lock`
store. Its schema is not the already-bound KV format accepted by
`TenantStore.migrate()`. Do not rename its tables, route it through that migrator,
or treat an email, namespace, filename or model attribution as authorization.

`tests/test_legacy_export_drill.py` exercises a minimal synthetic source, not the
private source database and not a production parser/adapter. No new runtime API,
source scanner, automatic conversion, owner inference or live writer is added.
It demonstrates this order using the existing ReviewedImporter:

1. Preserve a consistent SQLite backup. A separate WAL fixture proves a plain base
   file view misses a committed row that the SQLite backup includes. Both source
   connections remain open during that backup. This is local fixture evidence,
   not a production quiescence/timeout/encryption/retention procedure.
2. Export a sorted, versioned synthetic JSON view. Keep both the snapshot digest
   and export digest; JSON pointers identify fields in that exact export. Those
   bytes and review decisions must be retained for reproducibility. A digest
   alone is not evidence of consent, source truth or historical completeness.
3. Use explicit separate review decisions and exact current ImportPermits. Two
   synthetic accounts receive only their approved records. Unknown attribution
   stays in source quarantine; workflow goals stay workflow state. No arbitrary
   legacy SQL/FTS/goal schema is silently flattened into private memories.
4. Apply through canonical TenantAccess/ReviewedImporter. A valid account without
   an exact permit is rejected before store creation. Exact replay adds no
   revision; cross-account reads return no foreign record. Imported values retain
   source anchors in the existing claim envelope.
5. Restore a consistent canonical SQLite backup under the same owner binding and
   compare the full checked current record. Current revocation still denies reads
   and import after restore. The legacy snapshot digest and original row/goal
   counts remain unchanged.

Python3.12 focused drill: 2 passed. Full combined suite:785 passed,8
cloud-runner Ollama integration skips,8 subtests; focused lint and diff checks pass. These are deterministic storage/migration
checks; no GPU or model is needed. Real source data was not read or imported.
Full schema/version validation, bounded extraction, source lineage across changing
snapshots, review coverage/conflicts, policy-backed owner/consent mapping, protected
backup storage and restore to the actual service host remain live migration gates.
The existing reviewed importer requires history/get/put/import authority as used
by its implementation; personal notes read permission alone cannot perform import.
