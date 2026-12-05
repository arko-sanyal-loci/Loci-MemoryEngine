#!/usr/bin/env bash
set -euo pipefail
# Applies reviewed public-example recipes. Private configured inventory stays local.
base=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec bash "$base/install-cloud-repos.sh" --apply "$@"
