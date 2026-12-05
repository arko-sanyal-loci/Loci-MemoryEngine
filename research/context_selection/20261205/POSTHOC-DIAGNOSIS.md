# Exact identifiers and field coverage: exposed-fixture diagnosis

This is a **post-hoc diagnostic**, written after the failed study's answers and
scores were visible. It makes no new held-out, generation-quality or production
claim. The original protocol, worker, dataset, gold and measured scores remain
unchanged; the failed quality gate remains failed.

`diagnose_selection.py` parses only the deliberately regular fictional grammar
in this study. It obtains the target identifier from the question and requested
field names from the model-visible case, then requires exact identifier matches
in both subject positions of a note. It requires one unambiguous supporting note
per requested field within the whole-note budget. Previously measured Nomic
rankings order the eligible set; similarity never overrides identity or coverage.
Gold is read only after selection to count retained source IDs.

On these **already exposed** 64 cases, all required source IDs survive in 64/64,
versus 28/64 for the original unconstrained top3. This is a structural regression
diagnostic, not a new model success score. Zero new embedding or generation calls
were made. The two previously observed model failures despite sufficient support
are not solved or re-evaluated by source selection.

The six new negative/boundary checks cover missing evidence, ambiguity between
two matching records, insufficient note budget, unsupported query grammar and
incomplete rankings, full query/field agreement, plus source selection independent
of gold. Combined with the original fixture/worker tests, 15 checks pass.
Independent review caught a query-prefix-only validation gap; the full query is
now checked, including requested fields and tail, before any selection.
Missing/conflicting evidence
returns no complete selection instead of silently filling gaps with distractors.

Important limits:

- The parser knows the fixture grammar and field-label dictionary. It is not a
  general natural-language entity linker or validated personal-history parser.
- This dataset contains no competing versions of the same fact. Duplicate
  matching notes are conservatively ambiguous; no timestamp/version winner is
  invented. Version resolution still requires a separately specified contract.
- Here, after exact matching identifies one note per field, cosine only orders
  the already-required set. This does not show that Nomic improved. One- and
  two-field queries may select fewer than three notes; no equal token budget or
  new context-cost saving is claimed.
- It tests required-source retention only. It does not authenticate factual truth,
  users, records, workspaces, citations or consent; authorization remains upstream.
- Near-identifier distractors are excluded in this fixture grammar. That is not
  proof against arbitrary adversarial text or metadata in live documents.
- No live engine adapter, Arc route, vector index, database, service or dispatcher
  imports this helper. This adds research diagnosis, not deployed recall behavior.

Reproduce without model calls:

```bash
python -m unittest discover -s research/context_selection/20261205 -v
python research/context_selection/20261205/diagnose_selection.py /path/to/verified/results
```

The replay verifies frozen fixture and saved selection hashes, then reports
selection/source retention separately from answer quality. The saved selection
receipt remains private with the verified synthetic raw archive.

Next work needs an explicit structured entity/version/evidence contract integrated
after current per-user authorization, and fresh independently frozen evaluation
cases before any model-quality claim. Do not reuse these 64 cases as new held-out
evidence, silently relax golds, or admit the original selector to production.

## Existing CARD contract risk found during source review

At canonical engine `8ff38cf0`, CARD's knowledge-update branch resolves one record
per partition labels plus `entity_id`, using timestamp and ID tie-breaks. A pure
CPU probe supplying three different facts (offset, gain, interval) with the same
entity ID and timestamps1/2/3 returns only the interval record. This establishes
the current grouping behavior, not an observed private-memory loss: no live
records were read and `entity_id` may historically have denoted a fact key.

The next contract must distinguish entity identity from fact/attribute identity
before resolving versions. Otherwise a caller using entity IDs for instruments
or people could collapse unrelated attributes. It also needs explicit provenance,
revision/validity and conflict rules rather than treating a larger timestamp or
lexicographic ID as truth. No engine behavior was changed by this diagnostic.
