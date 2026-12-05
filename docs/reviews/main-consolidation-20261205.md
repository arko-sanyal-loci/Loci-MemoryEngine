# Canonical engine consolidation — 5 December 2026

This source integration combines the reviewed LOCI stack into `main`, preserving
both the staged module history and concurrent deployment-reference work. It does
not activate production routes, import private histories, install services,
start models, change network configuration or qualify a compression policy.

## Source pins and repository roles

The connector exposed 17 repositories under the current account. Two protected
memory repositories were classified from metadata only: their trees and blobs
were not read or copied. No repositories were visible for the secondary account
through this connection; that is an access limit, not proof of absence.

The public repository default heads and tree inventories were inspected, together
with their READMEs. This is a source-role and dependency audit, not a claim of
line-by-line review or production qualification of every application.

| Repository | Reviewed head | Integration decision |
|---|---|---|
| Loci-MemoryEngine | `1d674393e6186b89927a1c7847ac5588aade3f93` | Canonical library; preserve concurrent deployment reference files with safety repairs. |
| Loci-CoordinationBus | `06560b26e0251bcde1f0d7ec4e6d021e5d15c0eb` | Legacy source redirects to engine; current bus is already evolved here. |
| Loci-CoordinateBus | `9c97e3d9df276f0f2392773b6c400fe5458182f3` | Same seven code blobs as the other legacy bus; do not create another bus. |
| Loci-MemoryEngine-1 | `be257b992bdae12608998a11bac5dc8f9f785115` | Legacy RAG port already here; simplified engine/installer is superseded, not a second canonical database. |
| Loci-CARD-Papers | `020d4411dcde6e3c86497730027030d34ab71c21` | Publication archive, no executable code; retain separate citations. |
| Loci-CARD | `4cb5bca4371ed5d953c80ecb8e666986ca34ccf9` | Paper duplicate/redirect, not a missing CARD implementation. |
| Loci-CARD-Paper | `e44cf1cd64d26aedaa4cddeefca436430b395837` | Paper duplicate/redirect. |
| Arc | `99bdc0d25bb1ef24658b3fb6ee47cecaa69e3e8f` | Runtime/UI consumer; source merge does not merge or deploy the independent application. |
| Loci-EvidenceSystem | `80c6644825e2d1b3a2501b9e80c4de74edf521ff` | Consent-bound workstation/evidence/backup tools; keep encrypted private-store operations outside the public engine. |
| VisionHearing | `0399a9db11204a2b216c4a2978527372b6e85769` | GPU shader benchmark/playground, not memory retrieval or a validated live capture pipeline. |
| AcademicScheduler | `ccc199661c15a93ccfb29352f8068aea7f5ac0d2` | Independent scheduling application, not an engine dependency. |

Four other private application repositories remain separate consumers. Private
product code is not copied into a public library by this consolidation.
Legacy RAG blob comparison found six unchanged package files and five evolved
files; both bus repositories share identical code inventories. Existing canonical
RAG and bus tests exercise the evolved implementation, rather than replacing it
with older code. No branches or repositories are deleted or archived.

## Module and research union

- Staged module head: PR #41, `2cc5e04affb7d93408cab24350c80e968df10e17`.
  This contains #28 and #33–#40: scoped canonical storage/access, journal,
  gratitude/ethics, broker guards, QOL, offline quality, CARD/TRS/Nomic,
  staged compression, category-adaptive learning, scoped MCP, social context,
  stream extraction, semantic relevance and extractive output.
- Proxy safety PR #31 is already an ancestor of that head.
- Preserve all 8 exact research files from #30,
  `6a098763e51e5213381fa142a7bfd1982f4e0992`, and all 19 from #32,
  `4bfebe0275ad7af74f43f72f46d6d08f3d7f9388`. Local blobs/modes were checked
  against remote Git trees before importing; the studies were not rerun.
- The 128-call selector experiment failed its quality gate: 52/64 correct with
  full context versus 26/64 with Nomic top-three, despite 37.49% fewer prompt
  tokens. This policy remains unqualified. Category depth and semantic relevance
  are not calibrated confidence or proof of retained answer quality.
- Request-local vector preparation retains its measured CPU-only speed result
  and output equivalence receipts; no new GPU/performance claim is made here.
- Licensing PR #11 is a separate proposal, not silently adopted by a module merge.

## Review repairs before integration

The six outstanding inline comments on #28 were checked against the integrated
source and repaired with offline regression tests:

1. Consent grant/revoke state and epoch allocation occur under the same write
   transaction as the journal append; delayed grants cannot reuse a revoked epoch.
2. Retrieval reserves its write transaction before establishing its WAL snapshot,
   preventing read-to-write upgrade failures during concurrent heat reinforcement.
3. Validated provider completion releases its capacity before callbacks; callback
   submission of a follow-up job works even with one inference slot. Unknown or
   cancelled in-flight completion still retains conservative capacity accounting.
4. Optional neighborhood expansion takes at most 64 seeds while retaining all
   requested primary results at larger supported retrieval depths.
5. Independent synthetic benchmark sessions isolate participant history while
   preserving configured weights. Live `detect()` still supports within-user history.
6. Blind predictions use portable destinations and exclusive file creation;
   caller-selected parent directories are created without replacing prior output.

The historical corpus worker still pins its original metric hash. Its exact old
source is retained at `corpus_gpu/fixtures/frozen_metric_harness.py`, explicitly
as an archival fixture, while the current harness carries the fixes. Historical
receipts and scores are not relabeled as results of the corrected code.

## Deployment references remain unqualified

The concurrent deployment commit is retained as a parent. Its dry-run previously
sourced shell configuration and wrote manifests/directories; the live path could
delete destination files and restart services. `scripts/deploy.sh` is now a
nonmutating JSON planner; non-dry-run execution fails closed before effects.
Temporary fixture tests trap accidental SSH/Git/rsync/service/package invocations.

Container references use the actual ASGI module and API key, container DNS, and
loopback host ports. All compose services require explicit nondefault profiles.
The legacy shared-store MCP transport is blocked rather than advertised as a
scoped HTTP server. The user-unit reference no longer names a nonexistent
instance user. No container or service was started to verify these examples.

## Validation and remaining admission

The final integration receipt records the exact local tree, full pytest tally,
offline guardrails and GitHub CI head. Live Ollama integration remains skipped
when an endpoint is unavailable. Private ownership/consent, migrations, held-out
compression quality, real hardware telemetry, application pin updates and live
rollout remain separate, explicit admission checks. Source presence is not
production enablement or an automatic connection to a hosted Codex session.

Local candidate validation: 1,171 pytest cases and 438 subtests passed; eight
live Ollama cases skipped for an unavailable endpoint. Five new regression cases
all failed on the unmodified staged base and all passed after the repairs.
Additional offline suites passed: deployment tooling 60, evaluation 17, corpus
worker 4, proxy security 8, recovered context-selection checks 15, and sealed TRS
verification 5/5 suites on a disposable copy. Lint reported no new diagnostics
(12 known unused warnings); the visual guide, shell syntax and offline lockfile
check passed. These are source/offline checks, not live deployment claims.
