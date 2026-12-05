# Individual harm review policy — 4 December 2026

The user resolved PR13's open policy conflict: Arc should not accept harm,
especially serious harm to anyone; human review, separately consented further
research, transparent development and testing should follow scientific practice.
This changes the preview's explicit policy, not the evidence or old test expectation.

The old `0.65 * mean + 0.35 * max` blended cost remains visible as `blended_cost`.
The final `eth_value` is floored at maximum individual expected cost and credible
serious potential severity. On the existing0–7 pain scale,5–7 is the serious band,
consistent with the existing above4 redesign boundary. A nonzero asserted
probability or uncertainty makes that potential exposure eligible for review; a
zero aggregation weight, low probability or favorable average cannot suppress it.
These thresholds are policy constants, not scientific probability calibration.

Any nonzero estimated harm requires human review. Potential harm with uncertain
exposure or a probability too small for floating-point cost multiplication also
requires review: numeric zero is not proof of safety. A caller asserting exactly
zero probability and zero uncertainty can produce no review flag, but still gets
`execution_authorized=False` and `calibrated=False`. Inputs remain forecasts from
the caller, not independently verified truth or an authorization credential.

Results include machine-readable review reasons and an explicit separate-consent
requirement for follow-up research. Guidance pauses application and calls for human
review, source/evidence and uncertainty records, explicit hypotheses, alternative
designs and predefined acceptance tests. Human review does not automatically permit
harm. Research status is not consent; this module does not grant it or run studies,
contact participants, access private data or activate tools. Passive learning remains
outside this application-time preview.

This is an advisory library until the actual executor enforces its result with
current authenticated policy and consent. It cannot guarantee that an arbitrary
caller obeys the flag. No live execution gate, OIDC wiring or user database is
changed here. No whole-person goodness label, cross-user inference or claim that
all potential harms have been found is introduced. Raw per-entity impacts remain
in the result for transparent review. Goodwill reinforcement remains separate and
cannot authorize a next action or offset these review requirements.

Validation on the isolated PR13 source branch:324 tests passed,8 cloud-runner
Ollama tests skipped;44 focused ethics cases passed; changed-file pyflakes,
diff check and regenerated engine manifest passed. The previously failing severe
concentrated-harm regression now passes unchanged. New regressions cover zero
weight, low-probability serious exposure, uncertainty, nonserious harm, zero-reported
exposure and numerical underflow. This suite predates the unified candidate and
its count is not a regression comparison with that candidate. No research subjects,
GPU/inference or external data were used.

Because the existing preview derives excellence and application_heat from eth_value,
the stronger individual floor also changes those application diagnostics. Mean,
weights and concentration_share still describe the blended diagnostic but no longer
weaken the final worst-individual floor. Knowledge heat is preserved; actual memory
relevance/tiering, confidence trajectories and factual trust are not modified.
