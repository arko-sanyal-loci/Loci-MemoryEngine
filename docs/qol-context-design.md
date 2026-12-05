# QOL context stage: explicit intent, changing meaning and bounded reflection

Status: optional planning primitives, not a live ethics replacement. Reviewed
5 December 2026. Base is the tested engine/installer PR28 tree
`5a25dcc246f360f4bf04b990a7f777e7040284c5`, remote head
`ee323e7add44308e40d482176c2a3cffc50552c1`. This stage is stacked on that review
branch so its scope contains only these additions; it does not replay older PRs
or merge the unfinished integration into main.

## Distinctions that must survive integration

“Burn it all” can be venting, quoted speech, a literal instruction or an ambiguous
statement. “Please kindly archive and remove all files” can be a literal request
with serious consequences. The two phrases can share destructive imagery yet
differ in speech act, target, reversibility and authorization. Tone alone cannot
establish either intent or consent. The model's interpretation is a hypothesis.
When context is insufficient, ask a focused question rather than diagnosing an
emotion or silently choosing a destructive interpretation.

`IntentAssessment` deliberately consumes structured assessments; it is **not**
a working natural-language classifier. `response_plan` produces next review
steps, never an action permit. Even a fully specified benign request reaches only
manifest preparation. A live executor must separately verify exact targets,
recoverability, ownership, current consent and action authorization at dispatch.
Existing serious-harm and nonretaliation vetoes remain independent of a model,
goodwill, gratitude, politeness, a favorable average or a high similarity score.
Human review and further research require appropriate consent; this module does
not initiate research or contact anybody.

## Non-vengeance audit

For externally verified, independently deduplicated retaliation opportunities:

`conditional ratio = nonretaliatory choices / verified opportunities`.

Zero opportunities means **not estimated**, not perfect behavior. Unverified
observations remain in coverage, including allegedly non-opportunity rows. One
observed retaliatory choice fails the invariant even if the ratio is 0.99.
The triples contain no event IDs; this helper cannot detect replay, validate
upstream evidence or support population claims. It is an audit diagnostic, not
a person's moral rating and not a replacement for the existing hard veto.

## Event, interpretation and present context

The hypothetical fishing example is not a fact about Arko, Roza or their family.
A joyful event can remain joyful in the historical account while later recall
evokes warmth and sadness. A rod is a possible retrieval cue, not proof the user
wants that memory surfaced. Do not force grief, happiness, gratitude or a positive
reframing on anyone; let stated preferences and present purpose guide recall.

`MemoryMoment` binds the original account to a principal/workspace/scope and source
revision. `reappraise` emits a separate candidate with event, context and explicit
as-of times, stated affect, preserved original content/hash, and no persistence.
Time ordering is checked; times and meanings still require trustworthy upstream
provenance. Equality of identity labels is not authentication, and the processing
flag is not a consent collector. Before reading real records, use fresh
`TenantAccess` checks and purpose-specific permits; writes must use the canonical
append-only store with exact-parent correction, not a third database. No live
reader/writer/cache/vector integration is enabled by this change.

CARD may adapt retrieval depth and category relevance. That does not justify
rewriting an event or using present emotional valence as factual confidence.
Keep query relevance/heat, affect, evidence confidence and action authority
separate. Reappraisal can be uncertain, mixed, contradicted or withdrawn. A future
prediction must carry widening uncertainty rather than recycling an observation's
confidence; this stage does not introduce another forecasting formula.

## Passive reflection / shadowboxing

After an observed attempt, generate at most three alternative approaches under
an explicit source-context hash and fixed compute budget. `shadowbox_candidate`
marks them as simulations with unmeasured outcomes; it does not run a world model
or grant tool access. No recursive self-approval, fabricated user response or
imagined success may become a factual outcome or training label.

For a later real experiment, reuse `ScopedReflection` with exact attempt/artifact/
suite references, current review permit, independent outcome receipt and explicit
promotion review. Signed receipts attest what a runner stated, not causal truth.
Keep simulated and observed branches distinguishable throughout recall. Do not
optimize engagement, emotional dependence or number of messages as wellbeing.

## QOL proxies and evaluation

`compare_qol_proxies` compares five explicitly supplied task-level dimensions:
autonomy, privacy, burden relief, task progress and reported wellbeing. The scales
are **uncalibrated engineering inputs**, not validated clinical/QOL measurements.
No weighted average permits a gain in speed to erase a privacy loss; mixed
changes require user review, and serious harm blocks the comparison. This does
not prove wellbeing benefit, truth of reports or real-world safety.

Tests cover no-execution across all interpretation/harm/retaliation combinations,
strict booleans and nonfinite/huge inputs, exact scope binding, temporal ordering,
unchanged originals, mixed affect, simulated-evidence separation, missing metric
coverage and a 99:1 retaliation counterexample. Classification quality, genuine
human judgment, longitudinal benefit and real consent/revocation integration are
separate pending evaluations. See the proposed precollection human-test protocol and the
bounded prior-art review. No live user records are needed for these fixtures.
