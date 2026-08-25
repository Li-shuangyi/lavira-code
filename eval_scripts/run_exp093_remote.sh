#!/usr/bin/env bash
set -euo pipefail

gpu_index="${MIS_VLN_GPU_INDEX:?}"
deadline_epoch="${MIS_VLN_REMOTE_DEADLINE_EPOCH:?}"
code_root="/home/xky/Mis-VLN/lavira-code"
artifacts="${code_root}/artifacts"
mkdir -p "${artifacts}/experiments/EXP-093"
while nvidia-smi --id="${gpu_index}" \
  --query-compute-apps=pid --format=csv,noheader,nounits | \
  grep -Eq '[0-9]'; do
  if (( $(date +%s) >= deadline_epoch )); then
    echo "EXP093_GPU_WAIT_DEADLINE_REACHED:${gpu_index}" >&2
    exit 1
  fi
  sleep 30
done
telemetry="${artifacts}/experiments/EXP-093/gpu_telemetry.csv"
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
  ./eval_scripts/run_exp093.sh "$@"
