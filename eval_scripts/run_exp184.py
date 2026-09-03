#!/usr/bin/env python3
"""Run the known-positive crop-verification control for EXP-184."""

import argparse
import hashlib
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image

from eval_scripts.exp009_common import ROOT
from vlnce_baselines.lavira_main import VLMReasoningAgent
from vlnce_baselines.utils.api import LaViRA_API


PROTOCOL_PATH = ROOT / "experiment_protocols/exp184_crop_verified_positive_control.json"


def fingerprint(protocol):
    digest = hashlib.sha256()
    for relative in protocol["code_snapshot"]["files"]:
        digest.update(relative.encode())
        digest.update((ROOT / relative).read_bytes())
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts-dir", type=Path, default=ROOT / "artifacts")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    if fingerprint(protocol) != protocol["code_snapshot"]["sha256"]:
        raise RuntimeError("EXP184_CODE_SNAPSHOT_MISMATCH")
    frame = protocol["fixed_frame"]
    image_path = ROOT / frame["path"]
    if hashlib.sha256(image_path.read_bytes()).hexdigest() != frame["png_sha256"]:
        raise RuntimeError("EXP184_FIXED_FRAME_MISMATCH")
    if args.dry_run:
        print(json.dumps({"protocol_id": "EXP-184", "status": "ready"}))
        return
    required = (
        "LA_API_KEY", "LA_BASE_URL", "LA_MODEL_NAME",
        "VA_API_KEY", "VA_BASE_URL", "VA_MODEL_NAME",
    )
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise RuntimeError(f"missing required environment: {missing}")
    if os.environ["VA_MODEL_NAME"] != protocol["model"]:
        raise RuntimeError("VA_MODEL_NAME does not match protocol")
    output_dir = args.artifacts_dir / "experiments" / "EXP-184"
    if output_dir.exists():
        raise RuntimeError("EXP184_ARTIFACT_ALREADY_EXISTS")
    output_dir.mkdir(parents=True)
    (output_dir / "protocol.json").write_text(
        json.dumps(protocol, indent=2) + "\n", encoding="utf-8"
    )
    agent = VLMReasoningAgent.__new__(VLMReasoningAgent)
    agent.model = LaViRA_API(
        la_model_name=os.environ["LA_MODEL_NAME"],
        la_api_key=os.environ["LA_API_KEY"],
        la_base_url=os.environ["LA_BASE_URL"],
        va_model_name=os.environ["VA_MODEL_NAME"],
        va_api_key=os.environ["VA_API_KEY"],
        va_base_url=os.environ["VA_BASE_URL"],
    )
    with Image.open(image_path) as source:
        rgb = np.asarray(source.convert("RGB"))
    observation = agent.query_atomic_landmark_observation(
        rgb_image=rgb,
        landmark=frame["landmark"],
        search_region=frame["search_region"],
        heading_sector=frame["heading_sector"],
    )
    result = {
        "visibility": observation.visibility,
        "unknown_reason": observation.unknown_reason,
        "positive_grounded": observation.positive_grounded,
        "positive_semantically_verified": observation.positive_semantically_verified,
        "landmark_bbox_2d": (
            observation.landmark_bbox.to_tuple()
            if observation.landmark_bbox is not None else None
        ),
        "source_image_sha256": observation.source_image_sha256,
        "model_usage": agent.model.get_usage_stats(),
    }
    gates = {
        "known_visible_piano_authoritative_positive": observation.positive_grounded,
        "crop_identity_confirmed": observation.positive_semantically_verified,
        "same_frame_provenance_recorded": bool(observation.source_image_sha256),
    }
    summary = {
        "protocol_id": "EXP-184",
        "status": "passed" if all(gates.values()) else "failed",
        "fixed_frame": frame,
        "result": result,
        "gates": gates,
        "maximum_claim": protocol["maximum_claim"],
    }
    (output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))
    if not all(gates.values()):
        raise RuntimeError("EXP184_KNOWN_POSITIVE_CONTROL_FAILED")


if __name__ == "__main__":
    main()
