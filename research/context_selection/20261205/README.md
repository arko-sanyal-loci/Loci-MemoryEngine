# Public synthetic context-selection study — 5 December 2026

Status: protocol preparation; no model output observed from these fixtures.
This new study does not repeat or alter the frozen 4 December four-call microgate.

## Question and frozen design

Does selecting three of six fictional notes with Nomic retain answers and citations
while reducing the same 7B generator's prompt tokens? This is whole-note selection,
not learned summarization, physical memory paging, private-history ingestion or
general model tuning. All case text is generated locally from fictional facts.

64 cases independently choose one of four regular domains and 1–3 requested fields
from a fixed pseudorandom generator. Actual counts: software18, bibliography13,
dependency15, instruments18; one-field13, two-field20, three-field31. Each field
has one supporting note among six shuffled notes. Similar-identifier distractors
share vocabulary. No training split, tuning, label-conditioned selection, retries,
sample expansion, or repeated model calls after a failure. Gold never enters prompts
or selection. These are not independent natural-world requests or broad reasoning tasks.

Nomic on Intel11435 uses `search_document:` / `search_query:` and 768D cosine;
top3 ties break by source ID. Both arms preserve original note order. All selections
freeze before generation. A CPU Jaccard word-token top3 control reports evidence
retention; it has no generation arm, so no lexical answer-quality claim is supported.
Nomic must justify itself against this simple control before more realistic research.

The same pinned NVIDIA11434 `loci-coder:7b` answers all128 requests with temperature0,
seed65331, context8192, max384 output tokens and a field-name-only JSON schema.
Case order and 32/32 within-pair arm orders are randomized with seed8051205.
Exact string values AND correct supporting IDs for every requested field define
case success. Invalid inner JSON is a behavioral failure; no tolerant rescoring.
Unsupported/missing evidence may be answered null, which fails exact supported gold.

## Inference, cost and stop rules

Full baseline success B/64, conditional lost-baseline successes L/B, gains and all
four paired outcome cells are reported. Under declared IID Bernoulli assumptions
for this generator only, one-sided97.5% exact binomial bounds for baseline and loss
give at least95% simultaneous coverage by union bound. Gate: baseline lower>=.90
and conditional loss upper<=.08. At64 this passes only with B>=63 and L=0; it is
low-powered exploratory evidence, not a well-powered noninferiority certificate.
L/B conservatively bounds relative net accuracy loss (L-gains)/B; it is not the
observed overall accuracy loss. No result enables production or private ingestion.

Four batches of112 embedding inputs precede128 sequential generation calls.
Global20min hard alarm; request timeout60sec; no retries, fallback, pulls, unloads,
parallel generation or service changes. Both lanes idle and exact runtime/model
digests must pass before starting. A cooperative diagnostic flock cannot fence
unrelated clients. Every call rechecks metadata and sampled NVIDIA temperature<75C;
initial NVIDIA free memory>=7000MiB. Backend-reported >=90% GPU residency required
after responses. NVIDIA hardware is sampled at500ms; Intel hardware utilization
is unmeasured. Sampled thermal stops cannot prevent every transient/power fault.

Each attempt is fsynced before POST, raw response before parsing/scoring. A unique
results directory fences repeat launch; interrupted/invalid-runtime/truncated/missing
token/residency/deadline/metadata results stop the whole schedule, retain artifacts
and yield NO gate decision. No resume. An uncertain request may continue remotely;
do not restart workers or assume capacity freed. Stdout/stderr must be local files,
not the SSH terminal, to avoid the previous broken-pipe delivery failure.

Report actual provider prompt/output/cache counts, loads, latency and embedding cost
separately; UTF8 bytes are not tokens. Document sampling/cache/order limits. Source
and dataset hashes are frozen in protocol.json before any new model call. All inputs
are public synthetic; raw outputs are retained privately until bounded review.

## Sources and reproducibility

Primary sources checked5December2026: [Nomic task prefixes and768D](https://huggingface.co/nomic-ai/nomic-embed-text-v1.5),
[Ollama embed and truncate=false](https://docs.ollama.com/api/embed),
[Ollama generation schema/token fields](https://docs.ollama.com/api/generate),
[SciPy exact binomial intervals](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.binomtest.html).
Installed runtime must remain0.40.20; current online docs may describe newer features.
The worker records available fields and stops for missing required accounting.

Offline: `python -m unittest discover -s research/context_selection/20261205 -v`.
CPU analysis requires the existing cloud SciPy environment; workstation worker uses
standard library only. Model execution is workstation-only and once per frozen study.
