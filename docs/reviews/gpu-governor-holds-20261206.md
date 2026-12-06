# Preserve GPU planning holds before provider effects

Base: canonical main `da823b565d0e103555d2971d7e098e9996980aac`, engine tree
`9ee0852c111f7bd7e335a226d7f74ba2757a862c`. Review date: 6 December 2026,
Asia/Dhaka. All new evidence uses synthetic status values and mocks; no device,
model, driver, service, account, production store or website was changed.

## Reproduced failures

`route_inference` selected NVIDIA when `within_safety_margin=False` and headroom
was insufficient, as long as the local task count allowed another task. The Intel
route accepted a ready service despite missing free-memory observations. The
status function treated configured Intel capacity as entirely free, and marked
its unmeasured safety margin true.

The bridge's generation function replaced a queued/missing endpoint with its
legacy default before writing a Glassbox event and creating an HTTP client. A
routing hold therefore did not stop the outbound path. `complete_task` iterated
the same task queue that `allocate_task` can append to, allowing a blocked requeue
to keep extending the iteration. These are code/synthetic reproductions, not a
claim that they caused a particular workstation restart or network failure.

## Narrow change

Routing and local allocation share a conservative predicate: actual boolean
capacity/safety flags and finite nonnegative measured headroom sufficient for the
requested estimate. NVIDIA safety capacity is capped by observed total memory,
and inconsistent/non-finite samples are unavailable. Invalid estimates fail before polling/queuing. There is no
unsafe NVIDIA fallback, and an unmeasured Intel lane remains held. A live service
or render node is not evidence of safe headroom. Intel service probing is bounded
to three seconds and missing/permitted-denied telemetry remains unknown.

Combined free-memory and safety fields propagate unknowns. Design totals remain
explicitly labelled configured capacity, never measured free memory. Queue
completion iterates an immutable snapshot so requeue cannot extend the loop.

The bridge generation function rejects a hold, missing/invalid routing or an
unregistered endpoint with a neutral 503 **before** Glassbox/provider effects.
It never substitutes the default endpoint for a hold. Existing successful lanes
still require the server-configured endpoint mapping.

## Validation and limits

The baseline governor/broker suite passed even while both unsafe route outcomes
were reproducible with zero provider requests. The updated target suite covers
routing, shared allocation holds, non-finite/boolean/oversized headroom, invalid
estimates, service timeouts, unknown combined telemetry, bounded queue completion,
and the actual bridge function's pre-effect guard. The latter compiles the exact
function AST without importing the module's default StorageEngine constructor or
optional FastAPI package: it is not an ASGI, OAuth, private-store or production
integration test. Glassbox and HTTP client spies remain uncalled in denied cases.
The manifest is regenerated using the existing shared hash script; unchanged
bytecode-exclusion behavior is tested.

Before this patch, Arc runtime/scoped compatibility against the exact new main
package passed 212 unittest cases and 115 OIDC/scoped cases. A first scoped command
used a nonexistent test path and collected zero cases; only the subsequent correct
`tests/test_oidc_login.py tests_scoped_memory` result counts. A blob-API decoding
attempt failed before any source copy; the later raw-source copy verified all 71
expected Git blobs. Current patch results and exact-head CI belong to its PR.

This governor remains a process-local planning API with caller-supplied model
estimates; zero retains the legacy planning interface. It is not durable fleet
resource admission, authenticated per-user consent, proof of provider residency,
reservation fencing or an autonomous scheduler. Its in-memory task lists are not
proof that unknown remote work stopped. Real dispatch still needs those gates;
no paid fallback, model download, private-history training or frozen-study rerun
is added. Keep ArcNet dispatch/release holds until separately qualified. The
existing two unused imports in the bridge are unchanged baseline lint warnings.

## Existing CI audit failure discovered during review

The initial candidate's CI stopped before tests at dependency auditing, as did
unchanged base main. Job145914536055 reported `loci-memory-engine: distribution
marked as editable` under `pip-audit --strict --skip-editable`; no completed audit
or vulnerability-free claim follows from that failure. Historical failed runs are
retained; they were not blindly rerun.

The workflow now obtains an exact installed non-editable package list using
`python -m pip list --format=freeze --exclude-editable`, then audits that list with
`pip-audit --strict --no-deps --disable-pip -r ...`. The isolated runner installs
only this root project editable; that source is under review rather than a PyPI
third-party dependency. Installed third-party packages and the audit tool's own
packages remain in the pinned list. Strict failures remain enabled, no vulnerability
IDs are ignored, and no dependency constraint or protected pin changes. Resolver
execution is disabled because installed versions are fully enumerated; the audit
still queries vulnerability data. Exact-head CI must validate this repair before
merge. This changes audit input preparation, not the source package's security
claims or any production environment.

The repaired audit then completed dependency collection and reported the runner's
preinstalled `setuptools79.0.1`: `PYSEC-2026-3447` (listed twice by the feed) and
`GHSA-xmj3-9gf7-h52w`, with fixes up to84.1.0. CI now upgrades its build/audit
bootstrap tool to `setuptools>=84.1.0` before collecting the installed package list.
This upgrades the ephemeral runner rather than ignoring findings, uninstalling a
vulnerable package to hide it, changing project dependency pins or updating user
machines. Initial failed runs47596984198/47596989640 are retained; final audit/test
results must be checked on the new exact head.

With dependency audit passing, lint then exposed a pre-existing unused
`typing.Optional` import in the trading module already present on base main. The
patch removes that single unused import and regenerates the shared manifest. It
adds no trading feature, order execution, account configuration or dependency
change. The lint gate remains enabled and its baseline is not weakened.
