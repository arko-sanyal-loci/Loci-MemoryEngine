# CAL category staging and passive reflection — source checkpoint

Optional research-only stage on base `5f5c858d11368f3a02f291de3d6464264dc35e36`
(tree `a94ad2a17eea58dc43a4bc465e99e03e1996a91c`). No live ingestion, database
creation/migration, automatic memory/weight/policy update, model call, new weights,
private history scan, schedule, deployment or frozen-study rerun is enabled.

The historical `research/cal/cal_paper.md` describes heat-accumulated ethical
patterns and escalation thresholds. It is preserved as prior proposal text, not
runtime authority. This implementation **does not adopt delayed escalation for
serious harm, decaying harm into permission, or goodwill-based access rights**.
Immediate human review and existing non-offsetting harm/nonretaliation constraints
remain independent of category, accumulated history, preference, relevance or heat.
No source email, private attachment, personal account history or inferred authorship
is included in this change.

## Small explicit API

`loci_engine.cal_staging` provides immutable `SourceRef`, `Trace`, `Candidate` and
`StagingPermit`, and `CalStagingRouter(TenantAccess, authorize_stage=...)`.
`stage(credential, workspace, scope, candidate, history=(), preference='arc')`
performs canonical authorized **current** source reads only; there is no writer,
list-all, history scan, graph database, user-profile classifier or live route.

These CAL categories are explicit **candidate/evidence types**, distinct from
CARD's retrieval-query archetypes: literal source quotations, procedural/causal
hypotheses, speculative reflection and separately excluded emotional/person claims.
Task ID and supplied relevance are bound into the candidate hash; zero relevance
defers ordinary candidates. They are caller assertions, not learned likelihoods.
Arc is a routing preference only. A serious trusted severity floor still forces
human review even when relevance is zero or the preferred route is Arc.

The operator must supply a genuine current purpose-specific permit callback,
not request-body approval flags. It binds exact principal/workspace/work-personal
scope, issuer/subject, candidate+trace hash, purpose, consent reference and expiry.
The permit's severity floor and unresolved-conflict flag cannot be lowered by a
candidate. Any positive harm severity, credible/unknown harm, or unresolved typed
conflict requires human review; no grade ever grants execution. The current stage
does not run a semantic harm classifier or infer a missing concern as absent.

Canonical TenantAccess performs current get-grant checks, and the wrapper pins
issuer/subject and principal across callback invocations (including alias changes).
Every source requires an exact current record ID/revision/content hash and literal
quotation; all source refs are reread before release. Changed/stale/missing sources
fail, with no older-revision fallback. Stage permits are repeatedly revalidated,
including after the final policy lookup, with a final deadline check. All mutable
output is a candidate only; identity equality/source hashes are not authentication.
External policy/permit services are **not transactionally atomic** with reads or
returning data; this cannot revoke already admitted/disclosed material or defeat
same-UID compromise. Stronger deployments need their own admission service boundary.

## Emotions and critical-thinking boundary

Emotional interpretations, model-feeling claims, whole-person judgments and
unsupported causal fact assertions are excluded from canonical learning, with no
retained statement or source excerpts in that exclusion result. The code does not
formalize machine emotions or assign inferred emotional labels to actual users.

An attributed emotion quotation is allowed only as an exact, separately consented
source quotation, still outside canonical learning. Its source must contain the
strict `loci.attributed_quote.v1` record shape with exact `attribution_ref` and
`quote`. Duplicate JSON keys and guessed attribution are rejected. The attribution
is what the source recorded; it does not independently prove speaker authorship or
validate the feeling. Higher harm review takes precedence over every exclusion
route and prevents category/preference from hiding a concern.

Procedural/causal/speculative proposals require exact citations, bounded distinct
alternatives, a falsification test and a proposed experiment. Self-copying proposal/
alternative/test text is rejected. Statements remain **hypotheses**, not causal
findings or facts; a source quote reporting causation is still an attributed quote.
The structural checks cannot detect every paraphrased fallacy or decide whether a
real experiment is scientifically adequate. Independent review remains necessary.

The supplied trace is an operator-selected bounded candidate ancestry, not a scan
of a user's whole library. Repeated candidate IDs, verbatim normalized statements,
unknown parents, cycles and depth over3 fail. At most32 prior traces and3 parents/
alternatives are allowed. This is not a world simulator, autonomous scheduler,
recursive self-approval mechanism or trained critical-thinking evaluator.

## Reuse the existing reflection/outcome boundary

A reviewed staging result may be manually represented in the existing
`ScopedReflection.record` schema: exact goal/task/step/attempt plus contract,
artifact and suite hashes; source citations, alternatives and proposed falsifier
belong in the candidate lesson/description. This stage does **not** invoke record
or attach_outcome automatically and provides no shortcut through their grants.
Use canonical current get/put/reflect grants and CAS, then independently verified
outcomes and the exact `ReflectionPermit` path before attaching real evidence.

A staging permit is **not** an experiment-execution consent, signed outcome,
training authorization or promotion review. Simulation/proposed success cannot
sign its own real-world receipt. This module leaves `research_started`,
`experiment_authorized`, `persisted`, `fact_promotion`, `weight_or_policy_update`,
`authorization_granted` and `production_admission` false. Historical receipts remain
historical, never fresh execution authority. No new confidence accumulator exists.

## Verification scope

Synthetic temporary **existing canonical TenantStore** fixtures test exact current
citations with no source modification; principal/workspace/work-personal isolation;
revoked grants and purposes; alias/issuer-sub changes; source correction during
callbacks; final-policy revocation/expiry; immediate severity-floor/conflict review;
emotional exclusion and strict attributed quotation; causal/procedural test
requirements; lineage/parroting/depth bounds; immutable/strict numeric inputs; and
preference/relevance that cannot grant authority. No actual user database was
opened or populated, and no classifier quality, learning benefit, emotional truth,
public deployment or model performance was measured.
