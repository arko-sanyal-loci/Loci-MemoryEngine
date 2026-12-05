# Integrate repaired research source without production classification

Pinned source:PR22 head84810773c44cbcc717896fc38381fca1f8493f40, stacked on
Claude research branch feature/detection-fear-absence-v0.3. The branch's v0.3
label and checked-in v0.4 label are historical; this is not a validated new release.

The exact committed research/fear_and_absence subtree and its regression test
are retained, including original authorship/citation, caveats, public aggregate
GPU observations and graph. No dirty source-worktree files, private transcripts,
per-record pointers, source snapshots or vectors were copied. Git-object extraction
preserves exact source blob hashes; original worktrees remain untouched.

Four source-branch infrastructure files are reconciled rather than copied:

- CI: current extras/dev/test workflow is retained, with an explicit offline mocked
  worker test step added. The old source branch's narrower install change is obsolete.
- pyproject.toml: current dev extras already declare SciPy for empirical tests.
- goodwill.py: current finite-boundary/RPC candidate and lint cleanup are preserved.
- manifest.sha256: current engine digest is retained because only research/tests
  and documentation/workflow changed; do not restore the research branch's old hash.

The research harness is not registered in production chat, authorization,
confidence trajectories, gratitude or routing. LVC ceilings remain source policy
constants, not calibrated probabilities, moral/personality judgments or role grants.
UNKNOWN source stays invalid by default; labeling source FIRSTHAND does not verify
it. The optional SentenceTransformer mode remains historical research code and may
load weights when explicitly requested; it was not enabled or executed here. Do
not launch it under production routing or infer the no-download property of the
pinned local Ollama workers for this separate optional path.

Existing README/paper theoretical claims are preserved as historical research,
not endorsed as validated psychological or clinical conclusions. LTS remains a
lexical early/late proxy, PS uses caller assertions, and the compact LVC identifier
is a machine-readable string, not a guaranteed single tokenizer token. The original
public corpus run's880chunks/771messages measured embeddings and lexical/runtime
quantities; it established no person-level accuracy, social bias or clinical validity.
No Enron blind run, model download, GPU inference, tuning or live memory import
was performed in this integration pass.

Validation of the combined candidate:641 passed,8 cloud-runner Ollama tests skipped,
8 subtests;4 additional mocked worker tests passed; lint and manifest passed. A first
mistaken test invocation rechecked the unchanged637-test predecessor; the641 count
comes from the subsequent correct integration-worktree run. This is compatibility
and repaired-contract evidence, not real-world model-quality validation.
