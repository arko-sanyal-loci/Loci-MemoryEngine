See [targeted full-text addendum](fulltext-addendum.md) for three selectively reviewed primary papers; other reading limits remain in the source ledger.

# Evidence-bound episodic cue compression: research and proposal

2026-12-05. Bounded primary-source discovery and selected abstracts/metadata, not a systematic review or full-text proof audit. See source-ledger.json for exact reading limits. No runtime, proxy, database, OAuth or GPU changes.

## What the biological analogy supports

Human episodic memory links items to contexts rather than retaining an undifferentiated transcript. Tulving's episodic-memory account concerns remembered personal experience, not merely a database's what/where/when columns [T]. Davachi reviews relational item/context binding and medial-temporal structures [D]. A software event record can borrow useful relational organization without being biological memory, experiencing events, or reproducing hippocampal computation.

Zwaan, Langston and Graesser's event-indexing model explicitly concerns narrative comprehension: time, space, protagonist, causality and intentionality [Z]. Those five dimensions are promising retrieval cues, not an exhaustive human-memory schema or a mandate to infer someone's motive. Zacks and colleagues' event-segmentation account motivates testing boundaries when situations change [S]; automatically splitting on a topic shift can still sever a causal link. Preserve cross-event references and uncertainty.

Miller1956 discusses immediate-memory chunks AND absolute judgment, not a universal seven-visual-object limit [M]. Cowan2001 argues roughly four chunks under specified controls against recoding/rehearsal [C]. Chunk meaning and task conditions matter. Neither establishes an LLM fact budget. Test 5–7 as candidate settings against smaller/larger/token-matched baselines; do not advertise it as a brain-derived optimum.

Emotion can influence remembered detail and source attribution, but salience, vividness or confidence cannot certify correctness [E]. Schacter's constructive-memory account explicitly discusses errors accompanying adaptive construction [R]. Therefore preserve the original evidence and append contextual reinterpretations; never rewrite past statements merely because a newer summary seems coherent. Separate actual events from simulations and distinguish self-reported affect from model-inferred affect. A hypothetical fishing-with-father reappraisal is not a personal fact.

## Explicit cue taxonomy (engineering proposal)

| Cue | Source motivation | Required safeguard |
|---|---|---|
| Item/entity, actor and role | T,D,Z | Stable IDs; same-name disambiguation; no inferred ownership |
| Event/observation time, interval/order | T,Z | Separate time fields, timezone, uncertain ranges; never collapse updated/current/history |
| Place and environmental conditions | D,Z | Only stated/observed location; no hidden location inference |
| Activity/action and event boundary | S,Z | Link preconditions, transitions and outcome across boundaries |
| Goal/intention and causal relation | Z | Mark asserted versus inferred; correlation/order is not causation or permission |
| Outcome, unresolved question, dependency | Existing e+r/CARD + task needs | Record verification status; simulated outcomes never become actual ones |
| Affect/importance | E | Optional provenance-labelled cue; no diagnosis or truth weighting by emotion |
| Source modality, speaker, citation, revision | D,R plus evidence engineering | Preserve exact source pointer/hash and current revision; quoted instructions remain data |
| Negation, quantity/unit, exception, scope | Exact-fact requirements | Indivisible protected fields; do not token-prune a negation or unit |
| Access scope, revocation and consent | Security requirement, not biological claim | Filter before selection; neither heat nor relevance can override authorization |

## Prior art rules out broad novelty assertions

Selective Context already prunes less informative input units [SC]. LLMLingua uses coarse-to-fine budgeting and token compression [LL]; LongLLMLingua explicitly makes compression question-aware [LONG]. MMR trades relevance against redundancy [MMR]; Lin/Bilmes supply coverage/diversity-oriented submodular summarization [SUB]. Existing LOCI CARD, goal-conditioned decay and versioned facts overlap category-specific retrieval and heat-based selection. Combining biological vocabulary with these mechanisms is not evidence of novelty. Existing work's experimental gains cannot be transferred to this proxy or GPUs without testing.

A modest contribution to evaluate is **evidence-preserving, revision-aware selection across input, public task state and output under one measured budget**, with explicit failure behavior. This is a proposed integration specification, not an implemented or new algorithm claim.

## Proposed heat envelope and proxy integration boundary

1. Authorized candidate read through existing TenantAccess/scoped recall; freeze identity/workspace/scope and source revision set. Never read another store first and filter afterward. Recheck current permissions and revisions before release. No new memory database.
2. Construct evidence packets with stable source/revision, protected fields and cue links. Pin exact required facts, unresolved contradictions, permissions/denials and outstanding tool outcomes. Pinning cannot exceed authority; unauthorized packets are absent, not low-scored.
3. Score remaining packets with declared query relevance, task-dependency coverage and bounded recency heat. Reuse canonical loci_engine/heat.py hyperbolic decay `h/(1+elapsed/tau)` with existing units/class policy; query relevance is a separate selection feature. An earlier exponential illustration is superseded by this source-checked correction; it is not the runtime default. Never let age remove a still-current fact, unresolved commitment or revoked-permission evidence needed for a denial. Do not reinforce heat merely because a model repeatedly retrieved its own output.
4. Choose packets under an exact serialized-token budget, using a documented relevance/diversity objective or greedy coverage-per-token heuristic. Treat5/7 as optional packet caps, not the sole budget. MMR is not automatically a monotone submodular objective; no approximation guarantee without the actual function/constraints. Preserve causal/contradiction bundles rather than independently rank fragments.
5. At the existing proxy's proposed input hook, use extractive/structured packets first; leave policy/system instructions and current user request intact. Keep source references available for authorized expansion. Compression is a view, not deletion or a replacement archive. If mandatory evidence does not fit, abstain or use an explicitly approved larger local budget, never silently drop invariants or cloud-fallback.
6. Intermediate **task state** means concise goals, completed actions/receipts, pending dependencies, assumptions, conflicts and current limits. It is not a request to capture hidden model chain-of-thought. Summarize at stable event boundaries; preserve immutable action IDs and actual outcomes. Avoid repeatedly compressing an already compressed summary without consulting sources.
7. Output shortening happens only after evidence-linked answer construction: retain qualifications, citations, numbers/units, requested format and unresolved status. Short output is not proof input retrieval succeeded. Validate final text/schema separately from semantic correctness.
8. Measure total work: retrieval + compressor + model prefill/decode + expansion/correction, not just shorter prompt. Independent input/state/output toggles permit ablation. Freeze configuration and make rollback to the uncompressed authorized view possible. No proxy hook was inspected or enabled in this research task.

## Loss/risk matrix

| Compression choice | Material risk | Gate / measurement |
|---|---|---|
| Drop low-heat old item | Lose stable fact or long-lived commitment | Current-version and unresolved-goal recall; protected required facts |
| Merge similar entities/events | Attribute another person's fact | Exact principal/entity IDs; adversarial same-name cases |
| Drop qualifiers/units/negation | Reverse consent or numerical answer | Protected spans; zero-tolerance authorization false-allow |
| Merge time contexts | Present superseded fact as current | Revision/order accuracy; corrected-fact fixtures |
| Summarize emotional wording | Infer intent/diagnosis or erase nuance | Reported/inferred distinction; ambiguity/abstention scoring |
| Deduplicate contradictory sources | Hide disagreement | Preserve contradiction bundles and source provenance |
| Recursive state summaries | Drift, fabricate completed tool actions | Receipt IDs; source reconstruction and drift tests |
| Aggressive output brevity | Omit limitation/citation | Required semantic fields plus format check |
| Query-specific selection | Lose unexpectedly relevant later evidence | Authorized source expansion; delayed-query stress test |
| Compress then cache | Cross-user leakage/stale permissions | Scoped cache identity+revision; fresh authorization; no automatic cache activation |

## Small preregistered evaluation before paper claims

Create fresh synthetic scenarios spanning corrections, time shifts, co-reference, multiple people, causality versus temporal order, negation, consent revocation, conflicting evidence, incomplete outcomes and long gaps. Independent fixture authoring and dev/heldout split precede tuning. Compare authorized full context, recency-only, query retrieval, MMR/coverage, and proposed envelope at matched token/compute budgets; packet caps3/5/7/10 plus token-only selection. Separate each input/state/output ablation before combined evaluation. Preserve previous failed frozen studies; do not reuse their heldout answers to tune.

Report source-grounded accuracy, required-evidence recall, unsupported assertions, current-fact accuracy, abstention, authorization false-allow, task-state fidelity, exact output constraints, token counts and end-to-end latency/energy where measurable. A hard safety violation blocks promotion even if average accuracy improves. Include compressor failures and expansion costs; small samples imply uncertainty, not a universal optimum. Human QOL requires a separately consented longitudinal study, not synthetic-memory scores.

## Disclosure readiness

Possible TDCommons engineering outline: problem; prior-art table; packet schema and invariant fields; authorized selection flow; independently tunable input/state/output stages; pseudocode; failure/rollback; preregistered synthetic protocol; actual results only after execution; limitations. A source-cited design disclosure is possible without claiming novelty, patentability, consciousness or proven human-like memory. No submission is prepared or authorized by this memo alone.
