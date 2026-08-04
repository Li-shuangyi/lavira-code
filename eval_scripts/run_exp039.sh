#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source ./activate_env.sh
exec .venv/bin/python -m eval_scripts.run_exp039 "$@"
