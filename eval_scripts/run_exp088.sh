#!/usr/bin/env bash
set -euo pipefail

root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${root}"
exec .venv/bin/python -m eval_scripts.run_exp088 \
  --artifacts-dir "${ARTIFACTS_DIR:-artifacts}" "$@"
