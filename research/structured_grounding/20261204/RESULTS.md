# Structured source evidence rendering diagnostic — 2026-12-04

## Result and stopping decision

Pinned local NVIDIA `loci-coder:7b`, digest `daf0f5720a817732b9c6fc91468dfebc73b03075e620c6983651fcebeb287e16`. Four new development tasks compare raw Python/TOML/mapping inputs with a compact packet from the existing AST/TOML inspector. System/schema/options are identical; raw/structured order alternates by case. No inspected Python code is executed.

| Measure | Raw source | Structured packet |
|---|---:|---:|
| Exact accepted development cases |1/4|2/4|
| Invented exact target versions |0|0|
| Claimed installed-version evidence |0|0|
| Supplied citation-ID coverage |4/4|4/4|
| Input tokens,4calls |1116|2030|
| Output tokens,4calls |269|275|
| Median call wallseconds |0.85054|0.90262|

The frozen continuation rule required structured acceptance>=3/4, improvement over raw, no accepted-case regression and no structured installed-version claim. The candidate reached2/4, so the worker **stopped after8unique calls**. Reserved model cases were not executed; there was no retuning, retry, new weight download or cloud-model fallback. All8calls passed terminal-stop/context/pinned-digest/full-reported-GPU-residency checks. Maximum observed prompt+output token count remains below4096. Run elapsed9.22583s; hardware utilization was not sampled. Timing is descriptive, not a matched speed claim; structured input used more tokens, not compression.

Failures are concrete classification errors: raw source called an already-declared distribution missing; both representations treated an unmapped module as an undeclared install distribution; both marked a deferred/conditional import missing. The structured packet already exposed the correct unconditional_undeclared list, so blindly following a model render would discard available source evidence. No installation/action was attempted.

## Interpretation and deterministic control

The packet includes classifications computed by the parser. Any gain measures faithful use/rendering of deterministic evidence, **not additional autonomous model reasoning**. Supplied source-ID coverage is not per-claim entailment or proof of source ownership.

The no-inference parser-to-answer control matched8/8manually authored fixture answers, including the reserved CPU fixtures. CPU control elapsedapproximately0.000847s for the full8-case pass on the workstation; this is a tiny diagnostic, not a general throughput benchmark or independent model-reserved evaluation. The source parser has a narrow one-file contract, explicit caller-supplied import/local mappings and unresolved runtime/conditional/version limits.

A production-candidate `dependency_report` now renders those facts directly in the existing dependency_evidence module. It distinguishes mapped undeclared distributions from truly unmapped modules; exact target version requires one unconditional/non-URL/non-wildcard single== declaration. `===`, ranges, markers, URLs, duplicate/conflicting declarations remain unresolved. Every result says installed-version evidence is unavailable. Source/project/assertion hashes produce role-specific citations. The reporter does not install, import, resolve a whole repository or authorize access.

`check_dependency_rendering` recomputes the authoritative report from source and checks only the exact typed critical JSON fields, accepting citation/list reordering but rejecting invented facts, extra keys, duplicate/missing citations and boolean coercion. It does not validate freeform prose or approve an action. Callers should display deterministic facts or abstain rather than retry the model until it agrees. No application route was switched to this helper in this stage.

The candidate's critical fact fields match all8manual fixtures. Its hash-based source map differs from the supplied-ID GPU experiment: future prompts must use that actual map. The recorded model outputs are not silently rewritten and claimed as original validator inputs.

## Reproducibility and validation

The full frozen protocol hash is `76f20edcc14a74ab31466b9a4507d7860429f6a0113a00b38ce0de78ffdd07dd`. V2clarified the structured-only installed-evidence veto before any output; it did not change golds. The original full protocol and all CPU/reserved controls remain in the local/workstation archive. Public protocol-public.json exposes development cases and the full-protocol commitment while preserving the unrun reserved model challenge. Published records contain only8development responses. Public filtered controls are labelled as such; they are not falsely presented as the full raw private protocol/controls. Code/source/launch hashes and summary/runtime receipts are retained; verify_public_results.py recomputes public scoring without inference.

New helper validation on isolated Python3.12: full main-based suite **523passed,8Ollama integration skipped,8subtests passed**;20new source-rendering tests plus7existing inspector tests. Changed-file lint/diff checks and regenerated engine manifest pass. Counts differ from PR25's550because this branch is based on current main without the separate vector-index changes; no test was removed. Independent REVIEW.md checked fixture golds, stop logic, receipts and critical-field validator. This does not clear the broader generation, privacy or production-profile admission failures. Earlier benchmark scores are retained unchanged.

Only synthetic code/tasks were sent to the local model. No private memory, email, user profile, live store, service configuration or dependency installation changed. Source mappings/hashes are not truth, consent or authentication. A trusted caller must authorize inspected source and any separately proposed action before use.
