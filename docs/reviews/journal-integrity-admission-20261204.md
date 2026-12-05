# Consent journal integrity admission — 2026-12-04

Base: `081a7569ac85f1366b4258ae72cb1f558a63cb93`, PR12. This branch stacks on PR10; it is not the PR21 combined candidate.

The existing explicit `verify_chain()` could report damaged history while normal profile/consent operations ignored that result. Consent-state reads now require successful chain verification; append repeats verification under its SQLite write lock. A malformed/non-object payload produces an invalid verification result. Integrity failure raises `JournalIntegrityError` before deriving a profile, trusting consent state or extending history. Original rows are retained for recovery; no repair/rewrite is automatic.

Regression fixtures alter a closed/reopened disposable legacy journal: hash-mismatched object, malformed JSON, array and null. Each checks status, profile read/build, grant/revoke, feature write and internal append, preserved exact rows and released write transactions. Existing revoke/regrant epoch and SQL collision tests remain passing.

Validation: Python 3.12, `python -m pytest -q`: **314 passed, 8 skipped** (Ollama integration unavailable in this isolated Cloud test environment). Journal/stream subset: **29 passed**. Changed-file pyflakes and `git diff --check`: passed. Manifest tests pass; no loci_engine files changed. Counts apply to PR12's older branch, not PR21's separate 370-test candidate. No GPU/model call was necessary.

Limitations: complete-chain verification is O(n) per admission and is not a throughput claim. This detects damaged stored evidence against its stored hash chain; a same-UID/root actor can rewrite the whole chain/schema, and there is no external authenticated anchor. Read verification is not transactional revocation across a separate policy service. This journal still lacks verified user/workspace binding, canonical-store migration and live identity/consent service integration. Do not deploy it as user isolation or integrate a third independent live database. No live data, services or main branch changed.

GitHub CI is configured for main-targeted pull requests and main pushes on this branch, so PR12 (targeting PR10) does not automatically receive that workflow. Local results are not labelled GitHub CI results.
