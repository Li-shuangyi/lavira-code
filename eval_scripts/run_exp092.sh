#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${repo_root}"
export MIS_VLN_PROTOCOL_PATH="${repo_root}/experiment_protocols/exp092_map_boundary_repair_30x3.json"
runner=(.venv/bin/python -m eval_scripts.run_exp087 --artifacts-dir "${ARTIFACTS_DIR:-artifacts}")
"${runner[@]}" --stop-after-units 3
"${runner[@]}" --only-unit 16 --only-condition mechanism
exec "${runner[@]}" "$@"
