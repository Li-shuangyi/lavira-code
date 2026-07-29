"""Probe one saved frame with an activated landmark recovery context."""

import argparse
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vlnce_baselines.injection.landmark_mismatch_recovery import (
    LandmarkMismatchRecovery,
)
from vlnce_baselines.lavira_main import VLMReasoningAgent


class NoOpVisualizer:
    def _save_rgb_with_bbox(self, rgb_image, bbox):
        return None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", required=True)
    parser.add_argument("--landmark", default="red sofa")
    args = parser.parse_args()

    recovery = LandmarkMismatchRecovery(args.landmark)
    recovery.activate(
        source="vision_frame",
        location_id="2",
        negative_evidence_count=3,
    )

    image = np.asarray(Image.open(args.image).convert("RGB"))
    agent = VLMReasoningAgent(NoOpVisualizer())
    result = agent.query_llm(
        instruction=(
            "Leave the sauna and enter the pool room. Stand on the platform "
            "at the end of the pool near the red sofa."
        ),
        visited_targets=[{}],
        rgb_image=image,
        width=image.shape[1],
        height=image.shape[0],
        current_step=107,
        progress_analysis=(
            "The sauna has been exited and the pool room has been entered."
        ),
        expected_landmark=args.landmark,
        mismatch_recovery_context=recovery.prompt_context(),
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
