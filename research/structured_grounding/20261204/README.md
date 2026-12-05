# Static dependency report and local rendering diagnostic

Read [RESULTS.md](RESULTS.md) and [REVIEW.md](REVIEW.md). The model reached only2/4with structured evidence; it remains unadmitted. Deterministic source-derived fields are the useful control, not a claim of better model reasoning.

Public development source/golds and the full original protocol hash are in protocol-public.json. Four reserved model cases remain sealed in the local/workstation full protocol. run.py is the exact frozen runner and intentionally needs that unpublished protocol.json; it is not an automatically runnable new experiment from this public folder. Do not replace the missing protocol with a modified file and call that the original run. No weights are bundled or downloaded.

Verify the published development scores/runner hashes without inference:

```bash
python3 verify_public_results.py
```

The frozen dependency_evidence.py is the inspector snapshot from its pinned public commit, not a second live implementation. New report/checking APIs are in loci_engine/dependency_evidence.py. The public CPU/engine controls contain aggregate totals plus development-only records; full raw controls stay with the sealed protocol. Installed-version facts, permissions, freeform explanations and whole-repository correctness remain outside this narrow source contract.
