#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${repo_root}"
runner=(.venv/bin/python -m eval_scripts.run_exp170 --artifacts-dir "${ARTIFACTS_DIR:-artifacts}")
if [[ "${1:-}" == "--dry-run" ]]; then
  exec "${runner[@]}" --dry-run
fi
exec "${runner[@]}" "$@"
