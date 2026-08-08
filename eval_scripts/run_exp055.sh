#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
exec python -m eval_scripts.run_exp055
