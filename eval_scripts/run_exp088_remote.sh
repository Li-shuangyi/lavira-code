#!/usr/bin/env bash
set -euo pipefail

gpu_index="${MIS_VLN_GPU_INDEX:?}"
[[ "${gpu_index}" =~ ^[0-7]$ ]]
deadline_epoch="${MIS_VLN_REMOTE_DEADLINE_EPOCH:?}"
[[ "${deadline_epoch}" =~ ^[1-9][0-9]*$ ]]
while true; do
  gpu_uuid="$(nvidia-smi --query-gpu=index,uuid --format=csv,noheader | awk -F', ' -v target_index="${gpu_index}" '$1 == target_index {print $2}')"
  [[ -n "${gpu_uuid}" ]]
  if ! nvidia-smi --query-compute-apps=gpu_uuid --format=csv,noheader | grep -Fx "${gpu_uuid}" >/dev/null; then
    break
  fi
  if (( $(date +%s) >= deadline_epoch )); then
    echo "deadline reached while physical GPU ${gpu_index} remained occupied" >&2
    exit 1
  fi
  sleep 30
done
code_root="/home/xky/Mis-VLN/lavira-code"
artifacts="${code_root}/artifacts"
mkdir -p "${artifacts}/experiments/EXP-088"
telemetry="${artifacts}/experiments/EXP-088/gpu_telemetry.csv"
nvidia-smi --id="${gpu_index}" \
  --query-gpu=timestamp,index,utilization.gpu,utilization.memory,memory.used,power.draw \
  --format=csv -l 5 >"${telemetry}" &
telemetry_pid=$!
cleanup() {
  kill "${telemetry_pid}" 2>/dev/null || true
  wait "${telemetry_pid}" 2>/dev/null || true
}
trap cleanup EXIT

exec env CUDA_VISIBLE_DEVICES="${gpu_index}" \
  R2R_ENV_FILE="${R2R_ENV_FILE:-${code_root}/.env.r2r}" \
  ARTIFACTS_DIR="${artifacts}" \
  ./eval_scripts/run_exp088.sh
