#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${repo_root}"
exec .venv/bin/python -m eval_scripts.run_exp168 \
  --artifacts-dir "${ARTIFACTS_DIR:-artifacts}" \
  --only-condition mechanism "$@"
