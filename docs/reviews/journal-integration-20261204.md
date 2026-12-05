# Journal stack integration — 4 December 2026

Combines the tested unified candidate with PR10's journal/recall work and PR12's
integrity, lifecycle and consent-epoch repairs. Source PR12 head727f55b1 matches
tested local76717a03. Original source and other worktrees remain preserved.

Conflict resolution:

- Preserve every existing VectorStore method, constructor transaction, index
  manifest/identity guard, atomic batch write and verification behavior.
- Add source/page positional neighbors with stored seed hydration, guard checks
  in a read transaction even for empty/window0 requests, no heat writes, and
  bounded window0–8/64 seeds. Caller-supplied source/page cannot redirect reads.
  Invalid/noninteger/oversized positions do not become SQLite float coordinates.
- Retain current optional bridge/evidence/docs groups and SciPy dev dependency;
  do not promote old bridge dependencies into the runtime core. Regenerate
  uv.lock for current metadata instead of keeping a stale source lock.
- Keep the current release header and all prior changes; regenerate the engine
  manifest. The RAG classifier remains a compatibility re-export with explicit
  __all__, preserving both module APIs without a new unused-import exception.
- Preserve journal/stream code, scope categories, documentation, attribution,
  source tests and bounded neighborhood RAG integration. The private-connection
  cold-neighbor fixture now commits its own setup before the public read transaction.

No automatic journal activation/import was found in pipeline/config/MCP. The RAG
query path can expand positional neighbors for its supported categories; window0
disables expansion. This is not semantic graph traversal, complete evidence-set
recall or a relevance-quality claim. Counts bound requests/returns, not SQL scan
work or text bytes. Shared category assignment does not unify ranking: the legacy
RAG knowledge-update strategy remains heat-first; repaired engine CardRouter keeps
its newer version/relevance ordering. Separate query/neighbor handles do not provide
an atomic content snapshot, even though each neighborhood read is transactional.

Legacy RAG still uses config-selected VectorStore/embedding paths. A guarded
private index opened without the expected descriptor fails closed. Authenticated
private routing, current consent, prefix/model migration, cache/export/backup
isolation and restore-tested canonical migration remain required. Journal
user/environment labels are not user/workspace identity and are not automatically
mapped to work/personal. No live journal, second profile store or account was
created or populated. Direct legacy journal APIs remain trusted local calls.

Dependency verification: uv0.13.9 regenerated93 universal resolver packages, then
`uv sync --frozen --all-extras` created an isolated Python3.12 environment with68
platform-applicable packages. `uv pip check` found all installed packages compatible;
`uv lock --offline --check` passed. The initial offline resolver failed only for
uncached registry metadata; normal resolution succeeded. No models or weights were
downloaded and no live environment was upgraded. Resolution does not prove runtime
support on every platform/Python version. Current CI continues its declared pip
installation workflow; frozen-environment validation was run locally in isolation.

Clean locked-environment results:756 tests passed,8 cloud-runner Ollama tests skipped,
8 subtests;14 new neighbor-boundary cases passed within that total. Lint/PDF/manifest
checks passed. Additional required checks:60 deployment tests,17 evaluation tests,
4 mocked worker tests and5/5 sealed benchmark checks; sealed hashes verified and
benchmark rerun on a copy. Summary:journal-integration-checks-20261204.json.

Early neighbor tests failed fixture setup (missing model tag version/private file
mode), not model inference; corrected fixtures retain the strict production guard.
Independent review also found oversized JSON integer positions that SQLite could
extract as REAL; explicit signed64/integer-extraction checks and a regression fix
that issue. Existing guard/identity modules were independently compared with the
predecessor; no source-loss or auto-activation blocker was found. None of these
functional tests establishes generation/compression quality or live authorization.
