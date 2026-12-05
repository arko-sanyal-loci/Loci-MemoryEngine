# Preserving workstation setup validation — 5 December 2026

The reviewed setup was executed on a Linux x86-64 workstation after SSH host-key
verification and bounded post-boot health checks. The private 17-entry inventory
is accounted for as **9 dependency environments installed, 6 source-only
repositories and 2 protected repositories preserved**. Protected entries were
not opened, cloned, archived or ingested. These outcomes are dependency staging,
not a production build or service deployment.

## Exact sources and preservation

- Engine package: e96ce4540587264ae8214404825c345c7dfe3472,
  tree 8ef8a78c1b6312778e58390f8cc8a437b0a79145.
- Arc: 9f834b0c93fb9adcba46d58518d0e41eb6789f02,
  tree da9c88a3c21877104377a440cd36965d89af7500.
- Setup tooling/example: 1ed39bb7df2b06f83a983d9f570e65f52388e99f.

Fresh owner-private source snapshots and environments were used. Existing
desktop checkouts, uncommitted work, private databases and running application
services were not replaced. An exact engine 0.3.1 wheel from the same run supplied
Arc; its SHA256 is 274be26b39baa0d97764a0767a157ce07a71e05b4fef5bebb9c7bb2d3a958221.
Source pins, trees, source hashes, wheels and dependency freezes are retained
privately; unlocked inputs are not a production lock.

Exact shallow source exports were used where necessary, with original Git
commit/tree identity verified and missing parent history honestly marked. A
large existing documentation checkout was staged separately using its verified
current tree rather than transferring its full history. These source/code copies are not personal-memory
deduplication or an authorization source.

The existing trusted uv 0.13.9 executable was copied to the new private setup
folder and SHA256 checked before use. Python 3.12.16 environments and the explicit
Node recipe were isolated; no system Python, GPU driver or model installation
was changed. Existing Ollama processes/models were left in place.

## Fresh-host verification

| Check | Observed result |
| --- | --- |
| Engine full fixture suite | 990 passed, 110 subtests passed, 8 live-Ollama tests skipped |
| Arc runtime unittest | 124 passed |
| Arc combined profile/OIDC/scoped fixtures | 127 passed, 85 subtests passed |
| Arc media-route ASGI fixtures | 3 passed |
| Arc permission-card Node mocks | 7 passed |

Counts overlap and must not be added. Local model endpoints were overridden to
an unavailable loopback port during verification; no inference or frozen quality
study was run. Temporary test stores/cache paths were separate from user memory.
The engine's first invocation failed before collecting tests because it requested
an absent external subtest plugin; the corrected invocation used pytest's bundled
support. That failure was preserved, and the full suite ran once. Deprecation
warnings remain recorded: FastAPI/OpenTelemetry logs API and pytest asyncio
fixture-loop scope.

The prior Cloud Chromium desktop/mobile checks exercised actual recording-route
responses and CSP with fake devices and intercepted requests. The workstation
checks above do not claim real camera/microphone capture or another hardware UI
test. Browser/OS permission and verified server identity/consent remain separate.

## Limits and next gates

No application service was started by the installer; no private memory was
imported, migrated, generated, exported or used in tests. No merges, firmware
changes or production deployment occurred. Existing GPU/model processes were
observed, not certified for routing, residency or answer quality. The failed
compression-quality gate and original frozen results remain unchanged.

Client Install Script/Start Skill fields are not configured by saving their
files. Real Google identity/current processing consent, reviewed ownership,
scoped vectors/caches/queues/export/backup, whole-prompt budgeting, backend lease
attestation, restore-tested migration and representative local quality evidence
remain rollout requirements. Setup success does not bypass these gates.
