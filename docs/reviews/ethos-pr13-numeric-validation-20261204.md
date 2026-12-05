# PR13 numerical validation checkpoint — 2026-12-04

Reviewed base `c6ac851ba74dc225e5d92589817cc48caeeced22` on the existing application-guidance branch. This checkpoint is **not merge-ready**.

Repairs independent of the unresolved aggregation policy:
- Reject NaN/infinite/negative impact weights, zero total weight, and overflow of the weight sum before deriving an ethical preview. Individual zero weights remain supported when total weight is positive.
- Require positive finite epsilon; reject an epsilon that produces non-finite excellence. Valid-input averaging, 0.65/0.35 blend, grade thresholds and heat equations are unchanged.
- Reinforcement requires actual integer grades 0..7; booleans and fractional/non-finite values cannot masquerade as an observed grade.
- Correct the test module import to the installed `loci_engine.ethos_symprev` package. Regenerate the engine manifest.

Validation on isolated Python3.12: full pytest **315 passed, 8 skipped, 1 failed**. The eight skips are unavailable Ollama integration. The remaining failure is the preserved `test_severe_concentrated_harm_is_not_averaged_away`: maximal individual harm still produces grade3 under the documented blend, whereas the test requires >4. Targeted ethics/manifest run before the algebraically equivalent averaging expression was restored:37passed/1knownfailure; full final suite above validates the final expression. Changed-file pyflakes and git diff checks passed.

The numerical additions cover five invalid single weights, overflowed positive sum, six invalid/overflowing epsilons,16 invalid-grade/field combinations, and a valid zero-weight row. No test was skipped or weakened to hide the policy failure.

Policy decision remains unresolved: highest-individual-impact grade floor versus retained blended grade with a separate severe-impact warning. Changing either affects downstream guidance/excellence/heat semantics. These are uncalibrated design scores, not a measurement of a person's worth, clinical state or empirically established harm probability. This checkpoint changes neither policy nor live enforcement, makes no GPU claim, and does not deploy or migrate any database.
