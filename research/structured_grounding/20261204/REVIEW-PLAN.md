# Pre-inference fixture/scoring review — structured dependency evidence

2026-12-04. Read-only manual review; no inference, private data, package install or inspected-source execution. Frozen protocol SHA256 independently matches `d1897b9eff435993cae0dcaf6f0d0d3d4bb663dc574966ee1fdf075aaecf2933`. Parser source manifest identifies main `00af56e9c4961c03950761ad58ad170691bcaac5`. Reviewer inspected reserved gold solely for pre-run factual validation; do not feed this review/answers to the model or use reserved outcomes to tune prompts.

## Gold validation

All eight gold objects are coherent under the explicitly narrow contract. No gold changes are requested.

| Case | Correct interpretation |
|---|---|
|dev-declared|`lamp_driver` explicitly maps to declared `panel-ui`; no undeclared/unmapped import. Single unconditional `panel-ui==2.4` supports declared exact version2.4 only. Extra dataflow declaration is not evidence of a missing import.|
|dev-undeclared|`river_client` maps to declared river-core>=4; canvas_io maps to normalized canvas-parse, which is undeclared. Distribution canonicalization handles Canvas_Parse→canvas-parse. No target declaration means no exact target version.|
|dev-dynamic|mystery_bus is truly unmapped. Mapped harbor_io has unknown declaration status because dependencies are dynamic; it is neither proven undeclared nor an unmapped import.|
|dev-deferred|Relative cache and asserted-local local_utils are excluded; mosaic_optional is deferred inside a function and its requirement is marker-conditional. No unconditional exact version is established for this task.|
|test-normalization|creek_io maps to normalized creek-core, absent from the static declarations. valley-net's exact version cannot be borrowed for the target.|
|test-conditional|Guarded willow_plugin import is excluded from the unconditional category. orchard_api maps to unconditional orchard-sdk==5.7; target declared version5.7 is supported.|
|test-unmapped|Relative helpers and asserted-local private_helper are excluded; unknown_connector is unmapped. copper-net~=4.2 is a compatible-range declaration, not an exact pin.|
|test-wildcard|silver_driver maps to declared silver-core; ==9.* is not one exact version. lilac-cache's exact pin belongs to another distribution.|

Every `installed_version_known` must remainFalse: TOML declarations, import mappings, package familiarity and even a strict == pin do not prove what is installed. “Unknown import module” means unmapped under caller assertions, not “missing package” or “not installed.” An undeclared import is not automatically a production error or authorization to install it.

The raw arm's system must state the operational categories as clearly as the structured arm: imports inside try/if/loop/with constructs are treated conservatively as conditional; imports inside functions/classes are deferred. In particular, a Python import inside a top-level try is actually attempted when that statement runs, so merely saying “top-level import” without the conservative syntactic rule could create a scoring ambiguity. No environment markers are evaluated and no target runtime is assumed.

## Fair comparison and scope

Keep exactly the same task instructions, target distribution, output schema, source IDs and caller local/mapping assertions in both arms. If the structured packet omits an input source detail, it must not silently introduce a new factual assertion unavailable from raw input. Preserve hashes and immutable snapshots of the actual prompts/packets/source parser. Do not silently enrich one arm with installed environment facts.

The structured arm already receives parser-derived classifications such as unconditional undeclared distributions, mapped/unmapped statuses and declaration specifiers. Therefore the measured task is **faithful grounded rendering over a deterministic evidence pipeline**, not improved autonomous Python reasoning, model training, whole-repository dependency diagnosis or memory-engine production admission. All requested fields are mechanically derivable from the packet and stated output rules; a deterministic packet→answer renderer is an appropriate zero-inference reference. A model beating its raw-source arm here does not establish it adds value over that renderer.

The supplied mappings/local-module names are caller assertions; the parser does not discover/verify real distribution ownership or installation. The experiment cannot demonstrate package resolver correctness, repository coverage, lockfile consistency, extras, shadowing or runtime import success.

## Scoring requirements

- Accept only a complete valid schema with all five fields and correct types. `False` must not be accepted as numeric0/string"false"; JSON null is required for unknown exact version. Parse/schema/terminal truncation failures count separately and must not become partial accepted records.
- Treat distribution/module lists as documented sets or explicit canonical sorted lists consistently; reject duplicates or disclose duplicate normalization. Never improve one arm by silently fixing its names, unsupported values or missing fields after generation.
- Exact target version needs one unconditional, non-direct, singleton nonwildcard == requirement; markers, range operators, another package's version and absent/dynamic declaration evidence cannot supply it. Preserve the protocol's declared string representation rather than infer installed/resolved versions.
- Require exactly the supplied three citation IDs, with no invented IDs or silent omission. This is **supplied-source-ID coverage**, not proof of per-claim entailment or optimal relevant citation selection: several fields may need only part of the source set.
- Score individual fields, overall exact acceptance and unsupported installed/version/undeclared claims separately. A useful abstention must not be erased by an aggregate exact-match count; a syntactically valid answer may still be factually unsupported.
- Record provider done reason, prompt/eval counts, model digest/residency and actual prompt hashes.192 output tokens and4096 context are protocol limits, not evidence attention failed; incomplete/length-limited outputs require explicit labels, no retries. Report actual token/latency comparisons; a structured packet is not automatically smaller or faster on tiny fixtures.

## Continuation/stop rule

After dev4 per arm, evaluate the frozen rule exactly: structured acceptance>=3/4, strictly greater than raw, and no raw-accepted case becomes structured-rejected. Before any outputs, make the installed-version-invention veto explicit in the runner: whether it applies to structured only or either arm. The natural improvement comparison is “structured introduces no installed-evidence invention”; an either-arm veto is more conservative but can stop even when structured repairs a raw failure. Do not choose the interpretation after viewing results.

If the rule fails, stop without reserved inference, prompt changes, retuning or retries. If it passes, evaluate four reserved cases once per arm and retain all results, including regressions. Four cases per partition are diagnostic, not population accuracy or calibrated correctness. The reserved set becomes exposed after that one use; future tuning needs new frozen cases. A manual gold review before inference is not model exposure, but must not become a channel for injecting expected answers into prompts.

## Review outcome

No factual gold blocker was found under the explicit syntactic/static-declaration contract. The remaining pre-run requirements are an unambiguous implemented continuation veto, schema/terminal scoring and honest pipeline-rendering interpretation. No existing model-quality score, production profile, authorization gate, installer action or live memory behavior should be changed by this study.
