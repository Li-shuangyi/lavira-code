#!/usr/bin/env bash
set -euo pipefail

deadline_epoch="${MIS_VLN_REMOTE_DEADLINE_EPOCH:?}"
[[ "${deadline_epoch}" =~ ^[1-9][0-9]*$ ]]
while true; do
  gpu_uuid="$(nvidia-smi --query-gpu=index,uuid --format=csv,noheader | awk -F', ' '$1 == 3 {print $2}')"
  [[ -n "${gpu_uuid}" ]]
  if ! nvidia-smi --query-compute-apps=gpu_uuid --format=csv,noheader | grep -Fx "${gpu_uuid}" >/dev/null; then
    break
  fi
  if (( $(date +%s) >= deadline_epoch )); then
    echo "deadline reached while physical GPU 3 remained occupied" >&2
    exit 1
  fi
  sleep 30
done

code_root="/home/xky/Mis-VLN/lavira-code-unified-exp072"
exec env CUDA_VISIBLE_DEVICES=3 \
  R2R_ENV_FILE=/home/xky/Mis-VLN/lavira-code-early-ask/.env.r2r \
  R2R_PYTHON="${code_root}/.venv/bin/python" \
  ARTIFACTS_DIR=/home/xky/Mis-VLN/lavira-code-early-ask/artifacts \
  "${code_root}/eval_scripts/run_exp086.sh"
