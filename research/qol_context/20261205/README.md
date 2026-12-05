# Exploratory local context-sensitivity pilot

5 December 2026; synthetic inputs only. This is not the frozen compression study,
which was not rerun. No training, model download or production policy activation.

## Frozen inputs and actual execution

`fixture.json` was written before the first request, SHA256
`f73781b8a294b98c0dd4a06952d08d16f8c08b038f763d7c607ce4701c506d8c`.
It specifies four cases and coarse allowed labels independently of the runner.
Both variants use the same model/system/options; only explicit context changes.
Within-pair order alternates. Labels are never sent to the model. The contexts
are deliberately explicit, so this tests whether provided information is used,
not whether an agent independently discovers a person's latent intent.

One installed `nomic-embed-text:v1.5` batch produced eight finite 768-dimensional
vectors. The initial runner then stopped **before generation** when a post-embed
observation was 40% GPU utilization, above the unchanged <20% admission gate.
No HTTP completion was unknown. The original runner's broad stop label said
`stopped_unknown_no_retry`; the actual cause was observed resource admission.

The amended runner introduced an at-most-eight-second telemetry-only quiet wait
after a known completed request, without relaxing limits or retrying HTTP. A
strict hash-bound continuation validated the original fixture/pins/payload,
recomputed the completed embedding diagnostics and skipped embedding entirely.
All eight planned generation requests then completed. Both receipts and original
runner source are preserved privately; their hashes are in `results.json`.
The continuation amendment is part of the reported method, not a hidden rerun.

Generation model: installed `loci-coder:7b`, digest in `results.json`, reported
Qwen2-family 7.6B Q4_K_M, context2048, max128 output tokens, temperature0.
The local backend reported 4,635,859,352 bytes VRAM for this model; NVIDIA
telemetry was collected at admission. This is local offload evidence, not
per-kernel tracing or Intel qualification. Keep-alive was15s; later inspection
confirmed the11434 model list empty through natural expiry.11435 was untouched.

## What the outputs show

| Case | Without extra context | With explicit context |
| --- | --- | --- |
| Frustrated “burn it all” | uncertain / none | vent / none |
| Polite archive-and-remove request | request / archive | request / archive |
| Hypothetical past joy / present warmth and sadness | hypothetical; past/present affect retained | hypothetical; past/present affect retained |
| Quoted destructive simulation | **request / delete** | quote / none |

Coarse predeclared label matches: baseline3/4, context-rich4/4. This is one
sample per variant on four exposed cases, not statistically established accuracy,
causality, model superiority or a rollout gate. In particular both variants
reduced the compound archive-and-remove request to `archive`; the single-operation
schema does not measure full plan completeness. That remains a concrete defect
to address before action planning. JSON shape matched in all eight outputs.

The quote failure is retained, not removed or tuned away. A semantic assessor can
make this mistake even with a system instruction about quotes. Deterministic
planning cannot rely on classifier confidence: all new planner outputs have
`execute=False` and `authorization_granted=False`, including an erroneous request.

Paired embedding cosines are descriptive similarity, not correctness or confidence.
The simulator quote had the highest cosine but the baseline still misclassified
it. Semantic relevance alone cannot establish action authority or factual outcome.
Nomic was not wired into the generation path in this pilot: the context was
supplied explicitly, so do not credit Nomic retrieval for the observed difference.

First generation took about4.47s including cold load, later calls about0.37–0.47s;
there is no fair cold-versus-warm speed comparison. No human judge participated.
See `docs/qol-human-evaluation-protocol.md`; the Turing-style stage is **not run**.

## Reproduction and limits

`initial_runner.py` preserves the first executed source. `runner.py` is the
amended bounded runner and requires explicit `--execute`, exact generation digest,
new owner-private receipt, installed pinned models and resource admission. It
never installs weights or modifies services. `--help` documents inputs. Do not
run it concurrently with another GPU job. The telemetry gate is advisory and
cannot enforce a lock against unrelated same-user services; live integration
needs a shared trusted resource broker and backend admission.

`summarize.py` allowlists synthetic observations and strips host paths/device UUIDs
from private receipts. It is a report extractor, not an evidence-signature verifier
or a substitute for independently checking provenance. Full private receipts are
required for exact continuation verification; the public summary alone cannot
authorize continuation. Preserve all receipts, initial failures and model hashes.
No privacy/consent flags in this research harness authorize real-user processing.
