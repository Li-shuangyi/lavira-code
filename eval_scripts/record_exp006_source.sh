#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
TIMESTAMP="$(date +"%m%d-%H%M%S")"

export LAVIRA_EXP_NAME="exp006-source-${TIMESTAMP}"
export LAVIRA_PROTOCOL_ID="EXP-006-SOURCE"

cd "${REPO_ROOT}"
./eval_scripts/debug_r2r_episode.sh 312 \
    INJECTION.ENABLED True \
    INJECTION.CONFIG_PATH injection_configs/episode_312_incorrect_landmark.json \
    LANDMARK_NOT_OBSERVED.ENABLED True \
    LANDMARK_MISMATCH_RECOVERY.ENABLED False \
    DIALOGUE_RECOVERY.ENABLED False \
    DECISION_REPLAY.ENABLED False

echo "Canonical EXP-006 source: ${LAVIRA_EXP_NAME}"
echo "Trace: artifacts/runs/${LAVIRA_EXP_NAME}/traces/episode_trace.jsonl"
