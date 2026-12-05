# Protected-envelope staged compression experiment

**Research only, default disabled and unmounted.** This branch adds no HTTP route,
proxy hook, OAuth state, database, live tenant policy, model, GPU workload or
background job. The existing `loci_proxy/proxy.py` remains unchanged. Prior failed
compression quality gates and frozen studies are not rerun or superseded.

## Source/API scope

`loci_engine.staged_compression.AtomicFact` is an immutable source-record contract
supplied by an operator, with literal text, relevance, heat, category, source ID,
revision, recording time and dependency IDs. Atomicity/relevance/currentness are
not inferred by this module. A real adapter must obtain eligible canonical facts
under current TenantAccess/purpose consent; labels alone cannot do that.

`compress_packet(..., fact_budget=5|6|7)` keeps required facts and complete dependency
closure first. Missing/cyclic/future dependencies fail. Required closure over the
fact cap blocks with no partial context; explicitly requested `fallback='full'`
may override the **fact count**, but never a hard `max_units` cap. No answer is
invented or authorized. Optional facts rank by supplied semantic relevance first,
then category diversity, staged heat, time and ID **only within exact relevance
ties**. Required facts survive old age, zero heat or low relevance. Heat is never
factual confidence, consent or instruction authority.

The source registry for **all** supplied facts (IDs, revisions, times/dependencies)
and the entire protected envelope remain in every nonblocked output. Protected
owner/workspace/scope/consent fields, system/user instructions, uncertainty,
refusals and public checkpoint fields are never ranked or budget-trimmed. Blocks
release no partial packet. A source registry is provenance data, not evidence that
an operator's ownership/current-revision assertions are true.

`input_context_v1` and `task_checkpoint_v1` are the only packet types. “Intra” means
public goal/task/step/status and typed fact checkpoints, **not hidden chain of
thought**. Unknown checkpoint keys are rejected. This fixture reuses the same fact
bundle under both types to test representation/retention; it is not a measured
live agent reasoning pipeline.

Optional staging uses existing `loci_engine.heat.decay(h, elapsed, tau)`:
`h / (1 + elapsed/tau)`. The research grid uses tau multipliers0.5/1/2; existing
production heat defaults and laws are untouched. No exponential decay or global
memory-tier alteration is introduced.

`compact_output` only minifies complete structured JSON objects, preserving all
values/types/fields including answer, citations, refusal, uncertainty and unknown
future fields. Duplicate/nonfinite structured JSON is rejected. Unstructured prose
is returned exactly; no summarizing, refusal shortening or unsupported inference.

## Proxy compatibility experiment, not activation

`loci_proxy.staged_compression_adapter.ResearchCompressionAdapter` is a standalone
**unmounted sidecar**. Default OFF passes original request bodies without private
packet injection. Enabling requires an operator-owned binder and separately
supplied source packet; HTTP/client fields cannot configure either. Unsupported
streaming, legacy completions, embedding inputs and tool payloads are rejected
before transport. The adapter does not change proxy routing/authentication.

For enabled composition, the trusted binder is called at prepare, dispatch and
**after output transforms immediately before release**, with exact original
request/source-packet hash and pinned principal/workspace/scope/issuer/subject/
consent revision/expiry. These callback assertions are not independent consent or
OAuth verification. External policy revocation is not atomic with a model call;
no distributed transaction is claimed. Source packet data is deep-snapshotted
before callbacks; original privileged messages remain exact, with operator source
data appended as an explicitly marked data message. Do not treat that label as
proof a model resists prompt injection.

Prepared requests are instance-owned, bounded to32 outstanding objects and
single-use. Forged/replaced, foreign-instance or replayed preparations fail before
transport. A mode change cannot send a private prepared body through disabled
passthrough. Dispatch admission failures consume the preparation; an exception
after transport invocation reports outcome unknown and cannot be blindly retried.
Abandoned preparations remain in that bounded in-memory instance until it is
retired; this is not a durable queue, revocation service or recovery/outbox API.

Tests compose prepare → **actual existing FastAPI chat handler and real shared-key
check** → finish, using TestClient and mocked httpx backends for both Ollama and
IPEX. No sockets or models are contacted. Missing proxy auth denies before mocked
backend; enabled unsupported paths fail before dispatch. The existing shared
proxy key is **not per-user authorization**, so this experiment cannot enable
private production compression.

Only complete JSON-object strings in `choice.message.content` are minified for
downstream representation; normal prose, tools, usage and finish metadata remain
unchanged. No already-generated output tokens, decoding time or GPU cost is saved.
The old proxy's own provider conversion precedes this sidecar: preservation is
measured from the actual proxy response, not claimed for provider fields that the
old proxy may already omit. Outer JSON serialization is already compact in normal
HTTP transport, so pretty-wrapper savings are not an actual proxy bandwidth claim.

## Frozen fixture and measurement

`protocol.json`/`fixture.json` define4 authored synthetic cases, budgets5/6/7 and
three tau multipliers. Two are labeled development and two author-reserved, but
all were authored together and exposed: **not independent/blinded heldout data**.
No automatic best budget, tau, accuracy optimum or quality gate is selected from
the grid. See `literature/` for bounded source/read-level records. Miller/Cowan
findings do not establish5–7 arbitrary source records as an LLM optimum; fact
length, dependencies, task and tokenizer matter.

```sh
python -B research/staged_compression/20261205/evaluate.py --output /tmp/new-staged-results.json
python -B -m pytest -q tests/test_staged_compression.py tests/test_staged_proxy_adapter.py
```

The default metric is **UTF-8 bytes**, not estimated tokens. A real named tokenizer
callback may be injected; callback identity/correctness is an operator obligation,
not verified by a label. The unit cap includes the entire protected envelope and
source registry. Canonical full-input units are the selection baseline; pretty
full units and whitespace-only savings are reported separately. Do not multiply
input/state/output percentages with different denominators or call synthetic
bytes cloud-credit savings. No generation or model answer accuracy is measured.
Required evidence retention, whole-source text, metadata protection and explicit
blocking are necessary fixture checks, not a substitute for semantic quality,
MRR/recall and held-out answer evaluation. No production admission follows.

## Fixture results (not a quality or cost claim)

36 case/budget/tau configurations ×2 typed source stages =72 stage checks.
Input/state retention succeeds on48 stage outputs;24 block without partial
context. Required literal text, protected fields and the complete source registry
match on every released fixture packet. This is mechanical retention, **not**
model answer accuracy, semantic quality, user benefit or a calibrated8–10% bound.

| Fact budget | Packed configs /12 | Blocked configs /12 | Selection savings versus canonical full source bytes |
|---|---:|---:|---:|
| 5 | 6 | 6 | 26.97–27.14% |
| 6 | 9 | 3 | 19.96–20.47% |
| 7 | 9 | 3 | 13.30–13.49% |

The8-required-fact case blocks under every budget. The dependency case blocks
under5 and fits6/7. Tau multipliers change optional tie selections in the tie
case; required evidence remains invariant. No best budget/tau is selected.
The output object compacts308→213 UTF-8 bytes (30.84%) solely by whitespace;
this is not saved generation work. The input and state fixtures share facts,
so their savings cannot be added as if measured independent model stages.

Tests:29 passed plus30 subtests in the focused new/manifest/existing-proxy suite.
An initial test invocation in a different existing environment failed because
`dotenv` was absent before handler import; it was not an auth/transport success.
The final suite used the existing engine environment with dependencies already
present, without an install or weakened assertion. No actual backend/model call
occurred in either invocation.
