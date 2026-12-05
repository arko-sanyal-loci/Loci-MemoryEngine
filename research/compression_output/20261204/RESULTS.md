# Recovered four-call diagnostic — 5 December 2026, Asia/Dhaka

All four original provider responses and completed result records were recovered
after SSH reconnection. The eleven source-file SHA-256 values match the workstation
read-back manifest. Precommitted worker/protocol remain unchanged. Only one
four-call launch occurred; no retries, replacement outputs or new model calls.

The original worker summary records four attempts and four completions, with
BrokenPipeError and complete_schedule=false. The fourth result was written before
its stdout completion message failed. Preserve this harness failure; do not rewrite
the original summary as a clean run. Historical stdout observations remain intact.

| Call | Runtime/schema | Frozen exact fields | Wall seconds |
|---|---|---|---:|
| NVIDIA backup policy | Passed | All matched | 5.668 |
| Intel incident handoff | Passed | cause differed | 14.707 |
| NVIDIA incident handoff | Passed | cause, hypothesis_source differed | 1.721 |
| Intel backup policy | Passed | All matched | 1.486 |

These observations are not a causal model ranking. Models differ, calls are
sequential, and cold loads/cache states are uncontrolled. First NVIDIA/Intel calls
report approximately 3.983/12.359 seconds load duration; later calls reuse resident
models. Exact comparisons pass for two records. This is not a population accuracy
estimate or compressed-versus-uncompressed recall measurement.

## Frozen comparison versus manual reading

Both incident outputs use cause="unknown" rather than the frozen null gold. That
preserves unknown-cause semantics but fails exact comparison. NVIDIA incident
uses hypothesis_source="HYP-54" rather than "Omar": the source record instead of
the requested person. Its summary names Omar. These are separately described
representation/attribution differences, not changed golds or recalculated scores.

An exposed-output manual summary review compared each summary with every frozen
requirement. Both backup summaries preserve 11-to-17 supersession, unverified
restore and retention without asserting deletion permission. NVIDIA incident
preserves observed failures, Omar's unverified proxy theory, unknown cause and
restart rejection. Intel incident preserves observation, attribution/unverified
theory and rejection, but does not explicitly state the actual cause remains
unknown and ends with a dangling comma. Three summaries preserve the listed
requirements on this review; one omits an explicit distinction. This is an
assistant review of exposed synthetic outputs, not independent human adjudication,
blind replication or an acceptance claim. Original outputs/scores remain unchanged.

results/recovered-review.json contains parsed outputs, provider timing/token
metadata, original summary, manual notes and original file hashes. Original raw
receipts remain private. No host journal text is published. UTF-8 byte lengths
are metadata, not tokenizer-level savings or retained recall-quality evidence.

## Hardware and connection evidence

Recovered NVIDIA 500ms samples range from 13 to 4711 MiB used, with a sampled
maximum 98% utilization and 134.97 W draw. These are potentially overlapping
device samples with sampling aliasing, not isolated kernels or a dual-GPU
optimization curve. Intel hardware utilization was not sampled; reported GPU
residency is a different measurement.

Read-only boot evidence shows the current boot began 05:11 Dhaka, before the
05:49 responses. It does not support a reboot during this microgate. This corrects
the earlier provisional interpretation of the user's restart report; it does not
establish the SSH stream failure cause or exclude earlier restarts/power events.
Private bounded journals remain separate. Missing logs or normal temperatures
cannot prove absence of a prior hardware fault.

## Admission remains closed

All four requests are accounted for; do not rerun them. This diagnostic does not
establish the target 8–10% quality-loss bound, real-memory recall, per-user vector
isolation, optimal routing or production readiness. Earlier failed dependency
experiments and unused reserved cases remain intact. No service/model
configuration, clocks, power limits, private memories or production routes changed.
