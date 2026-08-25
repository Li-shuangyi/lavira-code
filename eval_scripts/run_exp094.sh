#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${repo_root}"
export MIS_VLN_PROTOCOL_PATH="${repo_root}/experiment_protocols/exp094_local_immediate_ask_conflict_gate.json"
exec .venv/bin/python -m eval_scripts.run_exp093 \
  --artifacts-dir "${ARTIFACTS_DIR:-artifacts}" "$@"
