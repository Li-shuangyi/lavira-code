#!/usr/bin/env bash
set -euo pipefail

gpu_index="${MIS_VLN_GPU_INDEX:?}"
deadline_epoch="${MIS_VLN_REMOTE_DEADLINE_EPOCH:?}"
code_root="/home/xky/Mis-VLN/lavira-code"
artifacts="${code_root}/artifacts"
mkdir -p "${artifacts}/experiments/EXP-091"
telemetry="${artifacts}/experiments/EXP-091/gpu_telemetry.csv"
nvidia-smi --id="${gpu_index}" --query-gpu=timestamp,index,utilization.gpu,utilization.memory,memory.used,power.draw --format=csv -l 5 >"${telemetry}" &
telemetry_pid=$!
cleanup() {
  kill "${telemetry_pid}" 2>/dev/null || true
  wait "${telemetry_pid}" 2>/dev/null || true
}
trap cleanup EXIT

exec env CUDA_VISIBLE_DEVICES="${gpu_index}" \
  MIS_VLN_REMOTE_DEADLINE_EPOCH="${deadline_epoch}" \
  R2R_ENV_FILE="${R2R_ENV_FILE:-${code_root}/.env.r2r}" \
  ARTIFACTS_DIR="${artifacts}" \
  ./eval_scripts/run_exp091.sh "$@"

