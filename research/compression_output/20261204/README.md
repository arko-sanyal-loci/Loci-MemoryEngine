# Synthetic compression-output microgate — 4 December 2026

**Status: interrupted; hardware incident reported.** The frozen worker ran once
following reconnection. Four generation starts and three completion messages were
observed before SSH disconnected; the fourth outcome is unknown. The user reports
that the workstation restarted or powered off. No raw result/telemetry files have
yet been recovered and no further inference is being run. See `RESULTS.md`,
`status.json` and `results/stream-observations.json`. The earlier blocked checkpoint
remains in Git history.

This is a four-call exploratory diagnostic, not a production profile, an estimate
of compression accuracy loss, or a benchmark of LOCI heat-tier recall. Two new
synthetic public-work handoffs are sent once to each existing pinned local model.
The earlier failed dependency experiments and their unused reserved cases remain
unchanged; this does not retry them.

## Frozen questions and measures

`protocol.json` fixes the sources, critical gold fields, manual summary requirements,
model digests, call order, schema limits, budgets and stopping rules before calls.
Each response must copy a literal nonce supplied only in the system instruction,
preserve current versus superseded values, negation, attribution and unknowns,
and return a summary of at most 180 characters. The nonce value is absent from the
user prompt and schema constraints; grammar cannot supply the correct value alone.

Typed critical fields, exact source-ID coverage, schema and runtime checks are
scored separately. Coverage is not per-claim entailment or ownership. A manual
review must check every predeclared summary requirement and unsupported operational
claims; correct structured fields do not establish faithful summary prose. Outputs
are retained without repairs, retries or score relaxation. Behavioral failures are
retained; runtime/schema/transport failures stop remaining calls.

Summary/source UTF-8 byte lengths are descriptive. They are not prompt-token
savings or a ≤8% relative-accuracy-loss result. There is no paired uncompressed
recall arm, held-out evaluation or population estimate. Fixed order, cold loads,
caching and possible unrelated clients prevent causal speed/model-rank claims.
Even four successful responses would only justify designing a larger unseen test.

## Runtime and provenance

The workstation has separate loopback services: NVIDIA11434 and Intel11435. This
experiment uses the installed 7B Q4_K_M and 30B Q4_K_M digests in the protocol;
it downloads no weights, creates no model tag, changes no service/configuration,
unloads no other job and has no cloud/provider fallback. Both lanes must initially
report no resident models. A cooperative diagnostic lock does not fence unrelated
clients; residency is checked before each request but cannot prove exclusive use.

Direct HTTP refuses proxies/redirects. Every generation has an fsynced attempt
receipt and its raw provider HTTP response saved before parsing or post-response
residency checks. A missing completion receipt is an uncertain attempt, not a reason
to repeat inference. Four attempted calls is the maximum. Output is capped at512
tokens and total reported prompt/output at4096; terminal stop and truncation flags
are checked. Socket timeouts use remaining elapsed budget, with after-read checks;
these are not preemptive OS time limits and cleanup may extend elapsed time.

NVIDIA memory/utilization/power are sampled every500ms by a sampler child owned
by this worker. Only that child is stopped. Intel hardware utilization is unmeasured:
the required telemetry tools were absent. Ollama-reported VRAM residency and launcher
device selection are separate evidence from physical utilization measurements.
No private histories, email, profiles or production databases enter this experiment.

## Preflight template audit

Both services reported Ollama0.40.20. Their shared wrapper only selects devices
and execs the actual Ollama ELF. The 30B model's displayed template was just
`{{ .Prompt }}`, which initially raised a rendering concern. Actual `/api/show`
selection fields resolved it: NVIDIA uses `gguf_chat_template`; Intel uses
`renderer_parser` with renderer/parser `qwen3-coder`. No template bug was established
and no runtime template change was made.

Official matching-version source explains why the short metadata template alone
is not proof that system instructions are dropped:

- [Generate rendering selection](https://github.com/ollama/ollama/blob/v0.40.20/server/routes.go#L644)
- [Show renderer metadata](https://github.com/ollama/ollama/blob/v0.40.20/server/routes.go#L1988)
- [Go-template parsing](https://github.com/ollama/ollama/blob/v0.40.20/template/template.go#L145)

Render-only debug requests may still load a runner; none were used as metadata
probes. Source review and renderer selection do not conclusively isolate intrinsic
model capability from prompt sensitivity. System-only nonce compliance is additional
bounded integration evidence, not proof of all prompt semantics or global safety.
