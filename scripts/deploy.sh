#!/usr/bin/env bash
# Source-only deployment planner. Live rollout is intentionally unavailable until
# current identity/purpose admission, migration/restore and target review exist.
# The original 3-target implementation is preserved in Git commit 1d674393.
set -euo pipefail
TARGET=""
BRANCH="main"
DRY_RUN=0
usage() {
  printf '%s\n' 'Usage: bash scripts/deploy.sh --target vps|workstation|laptop --dry-run [--branch REF]' \
    'Prints a source-only plan; does not read node configuration or contact targets.' \
    'Live deployment, pushing, installs, synchronization and service changes are not admitted.'
}
fail() { printf '%s\n' "$1" >&2; exit 2; }
while (( $# )); do
  case "$1" in
    --target|--branch)
      (( $# >= 2 )) || fail "Missing value for $1"
      if [[ "$1" == --target ]]; then TARGET="$2"; else BRANCH="$2"; fi
      shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) fail "Unsupported argument: $1" ;;
  esac
done
case "$TARGET" in vps|workstation|laptop) ;; *) fail 'An explicit vps, workstation or laptop target is required.' ;; esac
[[ ${#BRANCH} -le 128 && "$BRANCH" =~ ^[A-Za-z0-9][A-Za-z0-9._/-]*$ && "$BRANCH" != *..* ]] || fail 'Invalid source branch label.'
if (( ! DRY_RUN )); then
  printf '%s\n' 'Live deployment is not admitted. Use --dry-run for a non-mutating plan; complete the release/identity/consent/restore review before any separate rollout.' >&2
  exit 78
fi
python3 -I - "$TARGET" "$BRANCH" <<'PY'
import json,sys
print(json.dumps({'format':'loci.deployment-plan.v1','target':sys.argv[1],
    'source_branch_label':sys.argv[2],'mode':'source_review_only',
    'required_reviews':['exact source and target identity','current purpose consent and scoped transport',
                        'backup and restore evidence','dependencies and resource admission','separate rollout authorization'],
    'deployment_admitted':False,'targets_contacted':False,'files_changed':False,
    'services_changed':False,'models_started':False,'source_pushed':False}))
PY
