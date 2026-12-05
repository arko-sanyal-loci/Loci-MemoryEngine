# Reconcile PR13 into the unified candidate

Source policy:PR13 a86cfb5654cc4d9b9df591bf8a30708100b946b2, tested local
b53c5bc70b157094decdf096318299cde64d93f7. User explicitly requires individual
harm review, separately consented follow-up research and transparent scientific
practice. See serious-harm-policy-20261204.md for arithmetic, thresholds and limits.

All distinct source work is retained: preview module/tests, both historical research
packets and their policy updates, numeric-validation and current policy reviews,
and the four synthetic benchmark files. The source engine manifest is regenerated
for the combined tree rather than copied over current engine changes. Current
SciPy/dev/test configuration is preserved.

Four model prompt templates had contradictory permission language: grades0–4
could proceed, and learning was directed into a global Glassbox. Candidate prompts
now require pausing for review of identified/uncertain harm, preserve individual
severity, require separate consent for research, and keep private user/workspace
memory out of shared project learning. Ethical reflection and a preview grant no
tool authority or private-memory access. Learning itself remains unrestricted by
an application score. These are prompt instructions, not enforced authorization;
a trusted executor must still implement the actual decision/consent boundary.

All FROM and PARAMETER lines are unchanged from the unified predecessor. No
`ollama create`, weights, installed-model/digest update, inference or service restart
occurred. Candidate templates will need separately pinned rebuilds and task quality
checks before admission; existing model-quality failures still block promotion.

Combined validation:685 tests passed,8 cloud-runner Ollama tests skipped,8 subtests;
4 additional mocked corpus-worker tests passed. Lint/diff/engine manifest passed.
The existing synthetic benchmark was copied into an isolated evidence directory
and rerun on CPU: all605 grid configurations produced an exact report and SVG match.
The cases were already exposed; this is reproducibility, not new heldout evidence,
production sqlite-vec/Nomic validation or a speedup. Original report metrics remain
MRR0.7778, recall0.7222, full evidence-set retrieval0.6667, adversarial abstention1.0.
The failure cases remain intact. Verification: harm-integration-benchmark-20261204.json.

No code in this merge activates the advisory preview in a runtime executor, imports
personal memories, grants OAuth/consent, changes confidence or creates another live
database. Existing authenticated routing/migration and research-quality gates remain.
