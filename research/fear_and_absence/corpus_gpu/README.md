# Private bounded corpus pilot worker

No inference has been run by this staging task. `worker.py` consumes the existing local `other-sessions-verbatim.json` export directly; it does not copy source text or persist vectors. Expected shape is a top-level thread array containing source_status and messages with role/text/truncated/credential_redaction fields. Only end_of_reader threads and untruncated, unredacted user-role messages are eligible. Excluded gift/private-workspace and unavailable/unknown statuses are counted and skipped. User role is export attribution, not confirmation of a person's identity. Credential-pattern exclusion is conservative, incomplete and not a substitute for source approval.

Example on the authorized workstation, after a fresh service/resource check:

```bash
python3 worker.py --source /path/to/other-sessions-verbatim.json --out /new/private/run-directory --lane intel --digest 0a109f422b47e3a30ba2b10eca18548e944e8a23073ee3f3e947efcf3c45e59f --harness /reviewed/fear_and_absence_harness.py --harness-sha REVIEWED_SHA256 --max-chunks 16 --wall-seconds 120
```

Only pinned nomic-embed-text:v1.5, Intel11435 or NVIDIA11434 loopback; proxies and redirects disabled. No fallback, retry, download, model selection, installs or service changes. Requests are serial, <=1280 characters, truncate=false. Default16 chunks; explicit bounded maximum256 is a larger pilot, not an all-corpus switch. Wall budget applies to API phase; corpus loading/CPU parsing happens first. A timeout stops this worker but cannot guarantee cancellation of an already-running server request; inspect service activity before any later run.

Each single-chunk batch rechecks catalog digest and requires reported full VRAM residency afterward. /api/ps does not attest physical GPU identity; journal/device checks remain external. Embedding records contain dimension768, norm, vector checksum and adjacent-selected-chunk cosine, not vectors or input text. Similarity is a diagnostic, not psychological truth or observed real-world outcome.

ALF/CCD/FTO/DSS and pattern PRR are CPU lexical outputs from the exact hash-verified repaired harness; they are not GPU-generated scores. LTS is computed separately per selected thread only with >=3 distinct selected source messages, using bounded first1280-character excerpts; fewer messages yields null. GTR/DS/CS/AS/PS and real outcomes are null because the export does not establish their required measurements. No person/archetype labels are generated; source validity remains unknown/invalid. Do not interpret CPU/GPU diagnostic output as validated depression, narcissism, learning or intent assessment.

New output directory is mode0700, files0600; records include private source JSON pointers/text hashes, manifest and summary. This is private evidence, not a public-ready score release. Counts distinguish status exclusions, eligible chunks, selected chunks and completed GPU requests. Selected prefixes are not full source coverage. No claim that all variables or all sessions were processed. Keep source paths, pointers and any private details out of a separately reviewed public summary.

Four stdlib test functions use synthetic inputs and mocked API calls: exclusion/bounds, malformed vector/JSON/redirect rejection, successful pilot receipt and catalog failure. Tests use the sibling reviewed harness in the repository, or explicit CORPUS_METRIC_HARNESS for standalone development. Worker deployment accepts an explicit local harness path/hash. No actual model call or private export read occurred.

## Coverage across bounded batches

Manifest records UTC start time, worker/source/harness hashes and starting chunk cursor. Summary records total eligible chunks and next_chunk based on completed GPU records. After inspecting a successful pilot, continue into a NEW private output directory with --start-chunk NEXT and --source-sha SOURCE_SHA from the prior manifest. A mismatched or omitted source hash rejects nonzero continuation before GPU work. Every batch still has its own maximum256 chunks and hard wall budget; no automatic scheduler or retries. Aggregate only matching source/model/harness/worker manifests with non-overlapping contiguous intervals, and report excluded/truncated/unavailable coverage. A failed request is not silently retried. Per-chunk embedding wall time and Ollama duration fields support latency curves; absent model duration stays unknown. These are not validated behavioral accuracy curves.

## Frozen metric source

`fixtures/frozen_metric_harness.py` preserves the exact metric source pinned by
this historical worker (SHA-256 `e25a7ccf007b6d3897e5bb63d8c859202e48f89b57f623f9a491a128c18b7e8e`).
It is an archival reproduction fixture, not the current harness entry point.
Current benchmark session-isolation and output-path repairs are in
`../fear_and_absence_harness.py`; they do not retroactively change historical
receipts, scores or this worker's admitted source hash. No corpus job was rerun.
