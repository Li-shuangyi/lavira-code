#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
set -a
# shellcheck disable=SC1091
source "${R2R_ENV_FILE:-${repo_root}/.env.r2r}"
set +a
if [[ "${ALL_PROXY:-}" == socks://* ]]; then unset ALL_PROXY; fi
if [[ "${all_proxy:-}" == socks://* ]]; then unset all_proxy; fi
cd "${repo_root}"
exec .venv/bin/python -m eval_scripts.audit_exp164_route_terminal_rgb
