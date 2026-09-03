#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${repo_root}"
export MIS_VLN_PROTOCOL_PATH="${repo_root}/experiment_protocols/exp160_full_system_todo_negation_repair_30x3.json"
runner=(.venv/bin/python -m eval_scripts.run_exp087 --artifacts-dir "${ARTIFACTS_DIR:-artifacts}")
if [[ "${1:-}" == "--dry-run" ]]; then
  exec "${runner[@]}" --dry-run
fi
"${runner[@]}" --stop-after-units 3
.venv/bin/python -m eval_scripts.verify_exp160_smoke --artifacts-dir "${ARTIFACTS_DIR:-artifacts}"
exec "${runner[@]}" "$@"

