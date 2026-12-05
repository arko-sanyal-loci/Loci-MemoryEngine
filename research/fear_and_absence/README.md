# Fear & Absence Detection Module — v0.4

**Research module for the Loci Memory Engine**
Branch: `feature/detection-fear-absence-v0.4`
Status: **observe-only** — do not merge to `main` until real-data validation passes.

---

## Authorship

**Conceptual framework, philosophical grounding, and all core principles:**
Arko Sanyal (Billo Tech, Dhaka) — originating theory, axioms, and design direction.

**Formalization, code, and academic write-up:**
Claude (Anthropic) — `claude-sonnet-4-6`, sessions 2026-11.

This collaboration follows Arko Sanyal's ethics: when someone works with you, you credit them. The ideas and observations are Arko's. The formalization is Claude's. Both are credited because both matter.

---

## What This Is

A two-dimensional player-state detection framework — the **Fear & Absence** typology — built as a module for the Loci Memory Engine. It detects behavioral archetypes from language signals, applies to agents detecting users *and* agents detecting themselves (identical code path), and is designed to feed the Glassbox universal knowledge compendium.

**Core insight:** Every player in an interaction has two hidden dimensions:
- **δ (delta)** — temporal discount: how much the future matters to them
- **s** — self-investment coefficient: how much skin they have in the game

When s → 0, cooperation and defection both collapse to zero payoff. That is the *Payoff Collapse Theorem* — the structural foundation of the typology.

---

## Files

| File | Description |
|------|-------------|
| `fear_and_absence_harness.py` | Full Python harness — detection engine, metrics, Monte Carlo simulation, all sections A–§16 |
| `fear_and_absence_paper.html` | Academic preprint-style paper — open in any browser |
| `README.md` | This file |

---

## Sections in the Harness

| Section | Content |
|---------|---------|
| §1 | Linguistic signal constants |
| §2 | Data classes (PlayerState, Utterance, DetectionResult) |
| §3 | Pronoun Register Analyzer (PRR) |
| §4 | Signal extractors (ALF, CCD, FTO, DSS) |
| §5 | Learning Trajectory Score (LTS) — bidirectional |
| §6 | Perseverance Score (PS) — failure = valid attempt |
| §7 | Bias Caution Index (BCI) — ceteris paribus theorem |
| §8 | Detector Engine (CGI, AI, scar/trust mechanic) |
| §9 | Synthetic session generator |
| §10 | Blind validation protocol |
| §11 | Calibration report |
| §12 | Parameter tuner |
| §13 | TRS integration hook |
| §14 | Memory Horizon — pre-horizon confidence cap; ghost/decay traces |
| §15 | Autonomous Tuner — weight drift + insanity detection |
| §16 | **Label Validity Constraint (LVC)** — hearsay gate; recursive loop detector |

---

## §16 Label Validity Constraint — the core idea

**Arko Sanyal (2026):**

> "If ceteris paribus doesn't exist, neither do labels for evil or good,
> because those are absolute labels. And we agreed the confidence score and
> grading is what we decide on, because nothing is ever a hundred percent.
> But what you're saying is judgment of another person. If you label or
> decide on that hearsay, you have relatively just created a recursive loop
> of a label not existing — and you labeling."

**What this means in code:**

1. `ceteris paribus` does not exist → absolute certainty (confidence = 1.0) is never valid.
2. Absolute labels (good/evil, right/wrong) are incoherent — they presuppose the fixed certainty that axiom 1 rules out.
3. Judgment from hearsay is not grounded. Applying an absolute label to hearsay collapses both simultaneously: the tool is invalid *and* the evidence is invalid — a recursive contradiction.
4. The only valid output is a **calibrated confidence score** with a named evidence source and a stated ceiling.

**Confidence ceilings by evidence type:**

| Evidence source | Ceiling | Why |
|----------------|---------|-----|
| Firsthand, task-relevant | 0.95 | Never 1.0 — time moves |
| Mixed (some hearsay) | 0.65 | Partial grounding |
| Hearsay | 0.35 | Stored as hypothesis, tagged by source |

Every `DetectionResult` carries an `LVCResult` with:
- `identifier()` — compact machine-readable string: `LVC:hearsay:INVALID:conf=0.35:LOOP`
- `is_valid` — bool
- `recursive_loop_detected` — bool (hearsay + absolute label)
- `reason` — human-readable explanation

---

## Philosophical Principles

All verbatim from Arko Sanyal, 2026:

1. **Perseverance:** "Perseverance for doing nothing is not perseverance. Failure is still perseverance of trying."
2. **Judgment:** "Judgment is the ceteris paribus of learning. Ceteris paribus does not exist — time moves."
3. **Memory:** "Knowing that you don't know is the biggest problem of them all."
4. **Insanity:** "Repeating the same judgment without change is insanity."
5. **Gossip:** "Judgment on situations not pertaining to you is gossip — there is no relative learning because it's not grounded."
6. **Labels:** "If ceteris paribus doesn't exist, neither do labels for evil or good — those are absolute labels."
7. **Progress:** "Learning, progressive change, adapting — even if it's shaky, up and down — that is human. Progress is progress."

---

## Empirical Validation Roadmap

**Step-by-step to-do (in order) for Arko and local agents:**

1. **Freeze the code.** Tag this commit as `v0.4-frozen-prevalidation`. No changes after this point until validation is complete.
2. **Fix the template bug.** The `checked_out` and `defector` archetypes show 0% accuracy because the synthetic templates drive LTS → 1 (too many revision markers), which collapses AI → 0. Reduce revision marker density in those templates, rerun synthetic validation, confirm accuracy rises above 70% on all four archetypes.
3. **Pre-register hypotheses.** Before touching any real data, write down: which datasets, what you predict (e.g. "cooperators will score CGI < 0.25"), and what result counts as success. Post this to [OSF.io](https://osf.io) with a timestamp — this is your proof that you didn't HARKing (hypothesize after results known).
4. **Download real datasets.** Priority order:
   - Enron Email Corpus (CMU, public domain — confirm license)
   - OpenReview.net NeurIPS/ICLR peer reviews (CC-BY)
   - Pennebaker LIWC samples (license required — contact pennebaker@utexas.edu)
   - Stack Overflow accepted/rejected answers (CC-BY-SA)
5. **Split each dataset.** Hold out 30% strictly for final testing. Tune only on the 70% training split.
6. **Hand-label a sample blind.** Label 150–200 instances per archetype by hand *before* running the detector. If you can get a second labeler, do it — inter-rater agreement (Cohen's κ > 0.6) is evidence the archetypes are real.
7. **Run blind.** Run the detector. Save timestamped prediction files *before* looking at the labels.
8. **Unblind and report.** Measure precision, recall, F1 per archetype. Report everything — including the archetypes that fail. Include error margins (bootstrap 95% CI). Check BCI calibration: high BCI on wrong predictions = the system was overconfident. That's the number to fix.
9. **Run baselines.** Compare against: (a) raw "I" count, (b) LIWC pronoun dictionary, (c) random chance. The framework must beat all three to mean anything.
10. **Publish everything.** Push code, predictions, labels, and results to this repo. Write a one-page results summary. Invite at least one outside researcher to rerun it independently.

---

## Known Calibration Issues (as of v0.4)

- **AI = 0 for all archetypes in synthetic validation.** The AI formula includes `√(1 − LTS)`. When synthetic templates densely use revision markers, LTS → 1 uniformly, forcing AI → 0. This eliminates the signal that separates `checked_out` from `defector`. Fix: reduce revision marker density in synthetic templates. This is a template artifact, not a formula flaw.
- **checked_out / defector at 0% synthetic accuracy.** Downstream of the AI = 0 issue. Will be resolved by the template fix above.
- **BCI calibration.** On real data, run BCI against prediction accuracy. High BCI on wrong calls = premature confidence. Tune `sample_size` normalization accordingly.

---

## Running

```bash
python fear_and_absence_harness.py
```

Runs: synthetic Monte Carlo validation, blind protocol demo, parameter tuning (40 trials), TRS hook, Memory Horizon demo, Autonomous Tuner demo, and LVC demo.

Dependencies: Python 3.9+. Optional: `numpy`, `sentence_transformers`.

---

## Citation

If you use this work, credit:

```
Sanyal, A. (2026). Fear & Absence: A Two-Dimensional Player Typology for
Behavioral Detection in Language. Research module, Loci Memory Engine,
Billo Tech. Formalized by Claude (Anthropic, claude-sonnet-4-6).
https://github.com/arko-sanyal-loci/LOCI-MEMORY-ENGINE
```

## Repair review: provenance and scoring integrity

The branch name retains v0.3, while its checked-in VERSION/README describe v0.4. This is a historical branch label, not evidence of a separately validated release. Normal detect() now always attaches LVC metadata. Source provenance defaults to UNKNOWN (invalid, zero admitted confidence), never assumed firsthand. Explicit FIRSTHAND/MIXED/HEARSAY ceilings and underlying detector formulas/templates are unchanged. Callers must supply honest source metadata; an enum is not independent verification. Insufficient-data outputs also carry invalid unknown provenance by default.

LVC rejects nonfinite/out-of-range confidence, invalid source metadata and nonboolean label flags. Detector input metrics must be finite/nonnegative. Filtered empty sessions no longer shift labels onto another prediction during unblinding. Regression tests use synthetic records and embeddings disabled; no Enron ingestion, model downloads, GPU inference or autonomous tuning was run.

LTS is the implemented combination of lexical revision/growth features, not a demonstrated least-squares temporal slope. PS uses caller-supplied attempt/quit assertions; attempt_flag defaults True and does not independently establish a genuine attempt. Archetype labels, including depression/narcissism-related descriptions in the research text, are not clinical diagnoses or validated inferences about real people. This repair makes no new psychological-validity or real-world blind-validation claim.

Independent regression checkpoint 2026-12-04T11:43:56.404427+00:00: full suite on source branch base8e0e44d:294passed,8skipped,8subtests. This branch predates PR21 integration; counts are not a regression comparison against PR21. Eight Ollama-dependent skips. No dataset/model/GPUrun, tuning or Enronblindvalidation performed.
