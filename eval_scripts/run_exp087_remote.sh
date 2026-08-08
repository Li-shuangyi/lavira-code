#!/usr/bin/env bash
set -euo pipefail

code_root="/home/xky/Mis-VLN/lavira-code"
artifacts="${code_root}/artifacts"
mkdir -p "${artifacts}/experiments/EXP-087"

telemetry="${artifacts}/experiments/EXP-087/gpu_telemetry.csv"
nvidia-smi --id=3 --query-gpu=timestamp,index,utilization.gpu,utilization.memory,memory.used,power.draw --format=csv -l 5 >"${telemetry}" &
telemetry_pid=$!
cleanup() {
  kill "${telemetry_pid}" 2>/dev/null || true
  wait "${telemetry_pid}" 2>/dev/null || true
}
trap cleanup EXIT

env CUDA_VISIBLE_DEVICES=3 \
  R2R_ENV_FILE="${R2R_ENV_FILE:-${code_root}/.env.r2r}" \
  ARTIFACTS_DIR="${artifacts}" \
  ./eval_scripts/run_exp087.sh
