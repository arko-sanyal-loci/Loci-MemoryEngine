# Preserving repository dependency setup

This installer stages dependencies from reviewed committed source into a new
private snapshot/environment per repository. It preserves checkout HEAD, branches,
uncommitted files, active environments, databases and services. It never pulls,
resets, merges, pushes, migrates memory, downloads model weights, installs GPU
drivers or starts applications. Source readiness/dependency installation is not
a complete build, test run or production deployment.

The public example accounts for eleven work repositories whose canonical names
and public visibility were verified on5December2026. The owner's full17-entry
Cloud inventory is supplied privately; it is not published here. Protected
private/personal/backup categories are preserved without Git access, snapshotting
or hooks. Operational private-code repositories require their own authorized
checkout and reviewed recipe. A preserved/source-only entry is accounted for,
not falsely described as a running service.

```bash
bash tools/cloud-setup/install-cloud-repos.sh --plan
bash tools/cloud-setup/install-cloud-repos.sh --apply
python3 tools/cloud-setup/repo_installer.py --manifest /private/reviewed-repos.json --apply
```

Python3.12+, Git and uv are prerequisites. Node recipes additionally use npm.
Node26.14.0/npm11.21.3 are checked exactly; absent versions are installed in the
new run only. Application npmci disables lifecycle scripts and browser downloads,
so it is dependency staging, not a claim every native addon/application is built.
Only the pinned Node toolchain's necessary install hook runs. Python recipes use
explicit extras or frozen uv inputs; no automatic all-extras or arbitrary root
setup shell script is invoked. Unlocked Python inputs can resolve differently;
resolved versions and hashes are retained. This is not a production lock.

## Setup fields and workstation use

Do not paste a checkout-relative wrapper into a fresh setup field. Generate one
self-contained shell script that embeds the generic code and reviewed manifest:

```bash
python3 tools/cloud-setup/make-standalone.py --manifest /private/reviewed-repos.json --output /private/ARC-CLOUD-INSTALL.sh --mode cloud
python3 tools/cloud-setup/make-standalone.py --manifest /private/reviewed-repos.json --output /private/ARC-WORKSTATION-INSTALL.sh --mode workstation
```

Cloud mode applies by default; `--plan` overrides that for inspection. Workstation
mode refuses any host other thanarko-loci-workstation, uses
`~/LOCI-Workspace/repos` and private `~/LOCI-Archive/development-setup`, and allows
cloning missing authorized source. It does not repair display/driver settings or
create credentials. The generated full-inventory scripts remain private. Saving
a file does not configure the Codex client's Install Script/Start Skill fields;
those fields must receive the reviewed script/instructions through the client.

## Revisions and failures

Audited aliases accept renamed canonical origins without rewriting existing
remotes. Optional commit/tree pairs pin exact reviewed source independently of
checkout HEAD; both are reported. When a pin is already present, it is archived
read-only. `--fetch-pins` explicitly permits fetching a missing exact pin into a
new private bare repository; it does not fetch into or update the original.
Missing source clones require separate `--clone-missing`. Git authentication is
host-specific: connector access does not establish command-line Git credentials.
A missing/unavailable pin fails instead of silently installing older source.

An explicit `provide_wheel` recipe can build one wheel with the hashed static
project name/version. A later requirements recipe may declare an exact
`wheel_dependencies` provider mount/name/commit/tree from the same run. Before
dependency installation, the installer checks the original hashed direct VCS
requirement, audited repository name, provider identity, owner-only artifact and
SHA256, then supplies a private uv override. It never rewrites requirements or
reuses an arbitrary earlier wheel. Missing or changed provenance fails. This
allows the identical pinned engine source to supply Arc without transferring
connector credentials into command-line Git.

`--source mount=/existing/verified/checkout` selects a trusted alternate checkout
without changing it. This supports a connector-verified shallow source export
when direct Git transport is unavailable; its original commit/tree and shallow
boundary must be verified and reported separately. Never substitute an unrelated
local commit or claim a shallow export contains full history.

Each repository's explicit manifest hashes are checked before build commands.
Reports, original failures, private logs, source hashes and resolved dependencies
remain in unique owner-only run directories. Commands are sequential with bounded
process-group cleanup; one failure does not discard other work. No automatic
retry or environment reuse occurs. Retry only after a concrete correction or
source/recipe change, selecting affected repositories, and retain prior receipts.

## Credentials and filesystem limits

Build children get a minimal environment. SSH/API variables and arbitrary
NODE_OPTIONS/TLS-disable flags are excluded; inherited proxy/CA/package-index
settings, including NODE_EXTRA_CA_CERTS, are preserved without logging their
values. Local Git metadata also disables hooks/fsmonitor and optional locks.
Network clone/fetch can use existing Git authentication. TLS verification is not
disabled to fix certificate failures.

This is not an OS sandbox. HOME remains the user's HOME; same-UID hooks can still
read files accessible to that account. Trusted repository/build code and necessary
package registry configuration remain prerequisites. Never publish private run
logs, full inventory, credentials or user databases.

## Validation

```bash
python3 tools/cloud-setup/verify-preservation.py
```

Thirty-five synthetic tests cover dirty-source/live-DB/environment preservation,
committed snapshots, aliases, private exclusions, historical pins, isolated local
fetch fixtures, wrong-tree refusal before hooks, failure continuation, traversal/
symlink rejection, owner-only modes, credential/CA filtering and seven same-run
wheel provenance success/failure cases, plus faithful uv build-output metadata checks. They perform no
real package/network/model operations. Real install outcomes belong in separate
private receipts; fixture success does not prove every repository builds.
