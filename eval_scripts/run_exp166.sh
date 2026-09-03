#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${repo_root}"
runner=(.venv/bin/python -m eval_scripts.run_exp166 --artifacts-dir "${ARTIFACTS_DIR:-artifacts}")
if [[ "${1:-}" == "--dry-run" ]]; then exec "${runner[@]}" --dry-run; fi
"${runner[@]}" --stop-after-units 3
MIS_VLN_SMOKE_PROTOCOL_ID=EXP-166 .venv/bin/python -m eval_scripts.verify_exp163_smoke --artifacts-dir "${ARTIFACTS_DIR:-artifacts}"
exec "${runner[@]}" "$@"
