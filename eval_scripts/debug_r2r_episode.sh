#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${R2R_ENV_FILE:-${REPO_ROOT}/.env.r2r}"
EPISODE_ID="${1:-312}"
TIMESTAMP="$(date +"%m%d-%H%M%S")"
EXP_NAME="debug-ep${EPISODE_ID}-${TIMESTAMP}"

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
mkdir -p logs

echo "Single-episode diagnostic run"
echo "Episode: ${EPISODE_ID}"
echo "Experiment: ${EXP_NAME}"
echo "Trace: data/checkpoints/${EXP_NAME}/episode_trace.jsonl"
echo "Images: saved_rgb_images/${EXP_NAME}/${EPISODE_ID}/"

export CUDA_VISIBLE_DEVICES=0
export GLOG_minloglevel=0
export MAGNUM_LOG=verbose
export EGL_PLATFORM=surfaceless
export LAVIRA_LIVE_VIEW="${LAVIRA_LIVE_VIEW:-1}"

"${REPO_ROOT}/.venv/bin/python" run_mp.py \
    --exp_name "${EXP_NAME}" \
    --run-type eval \
    --exp-config vlnce_baselines/config/r2r.yaml \
    --nprocesses 1 \
    --episode-id "${EPISODE_ID}" \
    NUM_ENVIRONMENTS 1 \
    TRAINER_NAME lavira \
    TORCH_GPU_IDS [0] \
    SIMULATOR_GPU_IDS [0] \
    EVAL.EPISODE_COUNT 1 \
    TRACE.ENABLED True \
    RGB_SAVE_DIR "saved_rgb_images/${EXP_NAME}" \
    2>&1 | tee "logs/${EXP_NAME}.log"
