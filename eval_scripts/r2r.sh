#!/bin/bash

export GLOG_minloglevel=0
export MAGNUM_LOG=verbose
export EGL_PLATFORM=surfaceless
export LAVIRA_LIVE_VIEW="${LAVIRA_LIVE_VIEW:-1}"

# Generate timestamp for exp_name and log file
TIMESTAMP=$(date +"%m%d-%H%M%S")

# Create logs directory if it doesn't exist
mkdir -p logs

flag="--exp_name ${TIMESTAMP}
      --run-type eval
      --exp-config vlnce_baselines/config/r2r.yaml
      --nprocesses 1
      NUM_ENVIRONMENTS 1
      TRAINER_NAME lavira
      TORCH_GPU_IDS [0]
      SIMULATOR_GPU_IDS [0]
      "

echo "Starting experiment: ${TIMESTAMP}-api"
echo "Logging to: logs/${TIMESTAMP}.log"

export CUDA_VISIBLE_DEVICES=0

python run_mp.py $flag 2>&1 | tee logs/${TIMESTAMP}.log
