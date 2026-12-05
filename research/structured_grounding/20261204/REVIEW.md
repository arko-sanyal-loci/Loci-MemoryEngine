# Independent post-run review — deterministic dependency reports

2026-12-04. Read-only audit of frozen run/protocol/results and the new `dependency_report` / `check_dependency_rendering` implementation plus tests. No new inference, package/environment inspection, installation, private data or source changes.

## Run integrity and stop rule

- Current protocol SHA256 is `76f20edcc14a74ab31466b9a4507d7860429f6a0113a00b38ce0de78ffdd07dd`; v1 `d1897b9e...` is preserved separately. V2 resolves the pre-run veto interpretation: only STRUCTURED installed-evidence inventions veto continuation; raw mistakes remain recorded. The run follows that explicit rule.
- Independently verified all launch hashes for protocol, runner, parser and source manifest. Parser is pinned to main `00af56e9c4961c03950761ad58ad170691bcaac5` with source hash `a00033dd...`. The existing `inspect_dependencies` function's exact source text remains unchanged in the new helper candidate.
- Exactly8 unique development case×arm calls are recorded, four per arm. No reserved model call appears. Each receipt has the pinned model digest, full reported model VRAM allocation, terminal done/stop and prompt+output within4096. These receipts establish execution/runtime checks, not behavioral correctness or calibrated reasoning.
- Recomputed acceptance agrees: raw1/4, structured2/4; no previously accepted case regresses; no installed-version or unsupported-version claims appear. Structured fails the>=3 requirement, so the runner correctly stops without reserved inference, retries or retuning.
- CPU parser-to-answer control matches all8 manually reviewed synthetic gold objects in≈0.000847s. This includes reserved CPU cases, not reserved model inference or a new independent benchmark. It is evidence that these requested machine fields can be rendered without model generation.

## Actual failure location and costs

| Development case | Raw | Structured | Recorded distinction |
|---|---|---|---|
|declared|pass|pass|Both keep unrelated declarations separate and report target pin correctly.|
|undeclared|fail|pass|Raw names already-declared river-core instead of mapped undeclared canvas-parse.|
|dynamic|fail|fail|Both incorrectly put unmapped mystery_bus in the distribution missing list; structured packet's unconditional_undeclared is empty.|
|deferred|fail|fail|Both mark deferred/marker-conditional mosaic-optional missing despite the conservative task and structured classification.|

These are unsupported missing-distribution assertions, not malformed JSON, missing citations, inferred installed versions or demonstrated GPU exhaustion. The structured arm improved one case but still misrendered explicit parser evidence. That does not support admitting the local model profile for unattended dependency diagnosis.

Raw prompts total1116 evaluated tokens; structured prompts2030; outputs269 versus275. The structured packet costs more input tokens in this tiny study, so there is no demonstrated token compression or latency improvement. Recorded medians≈0.851s raw/0.903s structured and whole elapsed≈9.226s are one bounded run with load/cache/order effects, not a general speed benchmark.

All three supplied IDs were required. Passing that field is source-ID coverage, not per-claim entailment. Four development cases are not population accuracy, and reserved model performance remains unmeasured. A future prompt redesign needs a new frozen experiment; do not retrospectively relax this run's definitions or repeat it until it passes.

## New deterministic helper review

`dependency_report` recomputes AST/TOML evidence, canonicalizes the explicit target distribution, and returns the narrow machine facts plus input/source-assertion hashes and limitations. It does not execute inspected source, import target packages, discover distributions, resolve environment markers, read installed versions or grant install authority. Module mappings/local names remain caller assertions, not observed ownership or installation facts.

Exact declaration handling uses parsed `SpecifierSet`: exactly one unconditional, non-URL declaration with one nonwildcard `==` specifier yields a declared pin. Ranges, markers, URLs, wildcard pins, arbitrary `===` and conflicting/repeated declarations remain unresolved under the stated rule. The synthetic study's simple CPU oracle used a narrower startswith shortcut adequate for its eight cases; the production helper correctly does not generalize that shortcut to arbitrary requirements.

`check_dependency_rendering` recomputes the report from supplied source/options, requires exactly the five machine fields, validates string-list/version/real-boolean types, normalizes list order, and compares exact facts. Duplicate/extra/invented values do not silently become acceptable. A numeric0 cannot stand in for booleanFalse. It returns recomputed facts on mismatch rather than retrying the model. No false-approval blocker was found under this explicit critical-field contract.

Important limits:

- A matching critical-field object does not approve accompanying prose, actions, a whole model response, source ownership, authorization or correctness beyond caller assertions. Do not promote `matches=True` into permission to install or execute.
- “Authoritative” here means deterministic from the given inputs/rules; it does not establish that a caller's import mapping is true. Unknown modules are unmapped, not proof of a missing installation. Declared pins are never installed-version receipts.
- Hash citations bind input bytes/assertions, not authorship, consent or truth. Full report evidence retains declaration strings/caller assertions and can include private configuration details such as direct-reference URLs; it is not a secret scrubber or automatically public-safe artifact.
- One-file/static evidence does not cover repository-wide imports, lockfiles, extras, build-system resolution, dynamic imports, shadowing or target-runtime execution. Opt-in stdlib classification is only for the explicitly selected current interpreter.
- This is a deterministic evidence-rendering capability, not evidence of improved model internal reasoning, user memory quality, semantic recall or a calibrated task-confidence trajectory. Existing model-admission failures remain intact.

## Test/release conclusion

Root reports26 targeted tests passing (19 new plus7 existing), covering normalization, exact-versus-installed distinction, wildcard/URL/marker/ambiguous requirements, unknown categories, source hashes and strict rendering rejection. This reviewer inspected the tests but did not rerun the full combined suite; final manifest/hash/test receipt remains root's responsibility.

No factual gold revision or new inference is needed. Publishing the frozen failed diagnostic together with the deterministic report helper is justified as a scoped, reviewable response to the observed failure: **machine facts on CPU first, optional model wording checked against them**. Do not claim the model passed, the reserved model set ran, a production profile became safe, or installation/authentication/live migration was completed.
