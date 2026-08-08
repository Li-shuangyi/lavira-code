#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${R2R_ENV_FILE:-${REPO_ROOT}/.env.r2r}"
EPISODE_ID="${1:-312}"
if (( $# > 0 )); then
    shift
fi
if [[ ! "${EPISODE_ID}" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]]; then
    echo "Invalid episode ID: use only letters, numbers, '.', '_' or '-'" >&2
    exit 2
fi
TIMESTAMP="$(date +"%m%d-%H%M%S")"
EXP_NAME="${LAVIRA_EXP_NAME:-debug-ep${EPISODE_ID}-${TIMESTAMP}}"

if [[ ! -f "${ENV_FILE}" ]]; then
    echo "API config not found: ${ENV_FILE}" >&2
    exit 1
fi

set -a
# shellcheck disable=SC1090
source "${ENV_FILE}"
set +a

if [[ "${ALL_PROXY:-}" == socks://* ]]; then
    unset ALL_PROXY
fi
if [[ "${all_proxy:-}" == socks://* ]]; then
    unset all_proxy
fi

cd "${REPO_ROOT}"
ARTIFACTS_ROOT="${ARTIFACTS_DIR:-artifacts}"
ARTIFACT_DIR="${ARTIFACTS_ROOT}/runs/${EXP_NAME}"
mkdir -p "${ARTIFACT_DIR}/logs"

echo "Single-episode diagnostic run"
echo "Episode: ${EPISODE_ID}"
echo "Experiment: ${EXP_NAME}"
echo "Artifacts: ${ARTIFACT_DIR}/"
echo "Trace: ${ARTIFACT_DIR}/traces/episode_trace.jsonl"
echo "Images: ${ARTIFACT_DIR}/images/${EPISODE_ID}/"

export CUDA_VISIBLE_DEVICES="${CUDA_VISIBLE_DEVICES:-0}"
export GLOG_minloglevel=0
export MAGNUM_LOG=verbose
export EGL_PLATFORM=surfaceless
# Evaluation nodes may not have Hugging Face egress. Registered model assets
# are frozen in the local cache, so fail fast instead of spending minutes on
# network retries before using them.
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1

METADATA_ARGS=()
if [[ -n "${LAVIRA_PROTOCOL_ID:-}" ]]; then
    METADATA_ARGS+=(--protocol-id "${LAVIRA_PROTOCOL_ID}")
fi
if [[ -n "${LAVIRA_TRIAL_INDEX:-}" ]]; then
    METADATA_ARGS+=(--trial-index "${LAVIRA_TRIAL_INDEX}")
fi
if [[ -n "${LAVIRA_SOURCE_RUN_ID:-}" ]]; then
    METADATA_ARGS+=(--source-run-id "${LAVIRA_SOURCE_RUN_ID}")
fi

"${R2R_PYTHON:-${REPO_ROOT}/.venv/bin/python}" run_mp.py \
    --exp_name "${EXP_NAME}" \
    --run-type eval \
    --exp-config vlnce_baselines/config/r2r.yaml \
    --artifacts-dir "${ARTIFACTS_ROOT}" \
    "${METADATA_ARGS[@]}" \
    --nprocesses 1 \
    --episode-id "${EPISODE_ID}" \
    NUM_ENVIRONMENTS 1 \
    TRAINER_NAME lavira \
    TORCH_GPU_IDS [0] \
    SIMULATOR_GPU_IDS [0] \
    EVAL.EPISODE_COUNT 1 \
    TRACE.ENABLED True \
    "$@" \
    2>&1 | tee "${ARTIFACT_DIR}/logs/console.log"
