#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${R2R_ENV_FILE:-${REPO_ROOT}/.env.r2r}"

if [[ ! -f "${ENV_FILE}" ]]; then
    echo "API config not found: ${ENV_FILE}" >&2
    echo "Create it with: cp .env.r2r.example .env.r2r" >&2
    exit 1
fi

set -a
# shellcheck disable=SC1090
source "${ENV_FILE}"
set +a

# httpx does not understand the non-standard "socks://" scheme. Prefer the
# configured HTTP(S) proxy, which works with both Gemini and DashScope.
if [[ "${ALL_PROXY:-}" == socks://* ]]; then
    unset ALL_PROXY
fi
if [[ "${all_proxy:-}" == socks://* ]]; then
    unset all_proxy
fi

required_vars=(
    LA_API_KEY
    LA_BASE_URL
    LA_MODEL_NAME
    VA_API_KEY
    VA_BASE_URL
    VA_MODEL_NAME
)

missing_vars=()
for var_name in "${required_vars[@]}"; do
    if [[ -z "${!var_name:-}" ]]; then
        missing_vars+=("${var_name}")
    fi
done

if (( ${#missing_vars[@]} > 0 )); then
    echo "Missing required variables in ${ENV_FILE}:" >&2
    printf '  %s\n' "${missing_vars[@]}" >&2
    exit 1
fi

cd "${REPO_ROOT}"
exec bash eval_scripts/r2r.sh "$@"
