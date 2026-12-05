#!/usr/bin/env bash
set -euo pipefail
# Shell entry point for the reviewed public example; use the generator for setup fields.
base=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec python3 "$base/repo_installer.py" --manifest "$base/public-repos.json" "$@"
