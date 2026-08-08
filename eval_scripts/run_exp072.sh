#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
set -a
source "${R2R_ENV_FILE:-${ROOT}/.env.r2r}"
set +a
unset ALL_PROXY all_proxy 2>/dev/null || true
cd "${ROOT}"
exec .venv/bin/python -m eval_scripts.run_exp072 \
  --artifacts-dir "${ARTIFACTS_DIR:-${ROOT}/artifacts}" "$@"
