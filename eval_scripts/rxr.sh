#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${REPO_ROOT}"

export GLOG_minloglevel=0
export MAGNUM_LOG=verbose
export EGL_PLATFORM=surfaceless
unset DISPLAY

# Generate timestamp for exp_name and log file
TIMESTAMP=$(date +"%m%d-%H%M%S")

ARTIFACTS_ROOT="${ARTIFACTS_DIR:-artifacts}"
ARTIFACT_DIR="${ARTIFACTS_ROOT}/runs/${TIMESTAMP}"
mkdir -p "${ARTIFACT_DIR}/logs"

echo "Starting experiment: ${TIMESTAMP}-api"
echo "Artifacts: ${ARTIFACT_DIR}/"

"${REPO_ROOT}/.venv/bin/python" run_mp.py \
      --exp_name "${TIMESTAMP}" \
      --run-type eval \
      --exp-config vlnce_baselines/config/rxr.yaml \
      --artifacts-dir "${ARTIFACTS_ROOT}" \
      --nprocesses 1 \
      --use-rxr-100 \
      NUM_ENVIRONMENTS 1 \
      TRAINER_NAME ZS-Evaluator-mp \
      TORCH_GPU_IDS [1] \
      SIMULATOR_GPU_IDS [1] \
      "$@" \
      2>&1 | tee "${ARTIFACT_DIR}/logs/console.log"
