# Desktop corpus: measured local GPU run — 4 December 2026

Completed locally on an NVIDIA RTX5060Ti. This is an embedding/runtime and lexical diagnostic, not validated psychological assessment or classification accuracy.

| Observation | Measured result |
|---|---:|
| Eligible source messages | 771 |
| Eligible/completed chunks | 880 / 880 |
| Reported full-GPU-residency chunks | 880 / 880 |
| Embedding dimensions | 768 |
| Sum of batch wall times, including first load/checks | 21.233 s |
| Median embedding-request wall time | 6.569 ms |
| 95th percentile embedding-request wall time | 10.707 ms |
| Peak sampled GPU utilization | 18% |
| Peak sampled GPU memory | 540 MiB |
| Peak sampled GPU temperature | 55°C |

![Measured latency and GPU resource curves](gpu-curves.png)

Pinned model: nomic-embed-text:v1.5, manifest0a109f422b47e3a30ba2b10eca18548e944e8a23073ee3f3e947efcf3c45e59f. Hashes of the source snapshot, worker and repaired metric harness appear in aggregate-summary.json. A16-chunk pilot preceded four serial bounded batches; unchanged source/model/worker/harness hashes and contiguous non-overlapping intervals were verified. No retries, Cloud model API calls, new weights, private transcript publication or live memory ingestion. The graph includes a gap between telemetry runs; the sum of batch durations is not whole-session elapsed time. Initial cold-load latency is included. Telemetry samples at approximately200ms do not prove per-kernel utilization or exclusive attribution. /api/ps is reported residency; NVIDIA resource sampling independently observed PCI06:00.0 activity.

## Scope and exclusions

The source snapshot contains434 thread records. Only106 end-of-reader threads were eligible for parsing.324 unavailable threads,2 private-excluded threads and2 other incomplete/empty statuses were excluded. In eligible threads2072 message records yielded771 eligible user-role messages after981 non-user records,315 truncated/redacted/credential-pattern records and5 empty records were excluded. User role records identify export speech, not a verified unique speaker.880 selected chunks cover every eligible chunk under these rules, not every desktop JSON file or every historical conversation. Repeated text is retained for this replay; overlapping chunks were not reprocessed. Identical-message deduplication may change weighting in future experiments and requires a separately frozen protocol.

## Computed variables and limits

CPU lexical measures ALF/CCD/FTO/DSS and pattern PRR were computed separately from GPU embeddings. Summary means/quantiles are over chunks and depend on language, chunk length, code/pasted content and selection. They are not person traits. LTS remains a lexical early/late proxy over selected thread-message prefixes; batch-specific LTS values are private and are not combined into a life-growth score. Verified effort/outcomes, GTR, DS, CS, AS, PS and ground-truth labels are unavailable; no fabricated values, accuracy, F1 or probability calibration are reported.

GPU measurements include vector dimensions, norm/digest checks, adjacent-selected-chunk cosine and per-request durations. Adjacency may cross thread boundaries and resets per batch; it does not establish meaningful continuity or a similarity quality score. No comparison against a CPU embedding baseline or another model, no GPU speedup claim and no held-out accuracy test. A paired, independently labelled experiment is needed for behavioral conclusions.

## Reproduction and retained evidence

Use ../worker.py and its README with authorized local source/harness hashes. Raw per-record pointers/digests and source text remain private on the workstation; released files contain aggregate statistics, resource samples and chunk timing only. plot_results.py regenerates gpu-curves.png using Matplotlib; it is an analysis dependency, not a runtime requirement. Source content was never executed. The confidence ceilings remain policy constants. This run does not admit a model for production or replace consent/authentication checks.

Clean Python3.12 environment validation for the test-dependency fix:294 tests passed,8 skipped,8 subtests;4 corpus-worker mocked tests passed; lint baseline passed. SciPy is now declared in the dev extra, matching existing empirical tests. Ollama skips apply only to Cloud tests; the separately observed local corpus GPU run above completed. Recorded 2026-12-04T12:37:28.623579+00:00.
