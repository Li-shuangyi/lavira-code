#!/usr/bin/env python3
"""Run the fixed-frame atomic-positive authority probe for EXP-181."""

from __future__ import annotations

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


PROTOCOL_PATH = ROOT / "experiment_protocols/exp181_atomic_positive_authority_probe.json"


def fingerprint(protocol: dict) -> str:
    digest = hashlib.sha256()
    for relative in protocol["code_snapshot"]["files"]:
        digest.update(relative.encode())
        digest.update((ROOT / relative).read_bytes())
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts-dir", type=Path, default=ROOT / "artifacts")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    if fingerprint(protocol) != protocol["code_snapshot"]["sha256"]:
        raise RuntimeError("EXP181_CODE_SNAPSHOT_MISMATCH")
    image_path = ROOT / protocol["fixed_frame"]["path"]
    if hashlib.sha256(image_path.read_bytes()).hexdigest() != protocol["fixed_frame"]["png_sha256"]:
        raise RuntimeError("EXP181_FIXED_FRAME_MISMATCH")
    if args.dry_run:
        print(json.dumps({"protocol_id": "EXP-181", "status": "ready"}))
        return

    required = ("VA_API_KEY", "VA_BASE_URL", "VA_MODEL_NAME")
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise RuntimeError(f"missing required environment: {missing}")
    if os.environ["VA_MODEL_NAME"] != protocol["model"]:
        raise RuntimeError("VA_MODEL_NAME does not match protocol")
    output_dir = args.artifacts_dir / "experiments" / "EXP-181"
    if output_dir.exists():
        raise RuntimeError("EXP181_ARTIFACT_ALREADY_EXISTS")
    output_dir.mkdir(parents=True)
    (output_dir / "protocol.json").write_text(
        json.dumps(protocol, indent=2) + "\n", encoding="utf-8"
    )

    agent = VLMReasoningAgent.__new__(VLMReasoningAgent)
    agent.model = LaViRA_API(
        va_model_name=os.environ["VA_MODEL_NAME"],
        va_api_key=os.environ["VA_API_KEY"],
        va_base_url=os.environ["VA_BASE_URL"],
    )
    with Image.open(image_path) as source:
        rgb = np.asarray(source.convert("RGB"))
    observation = agent.query_atomic_landmark_observation(
        rgb_image=rgb,
        landmark=protocol["fixed_frame"]["landmark"],
        search_region=protocol["fixed_frame"]["search_region"],
        heading_sector=protocol["fixed_frame"]["heading_sector"],
    )
    result = {
        "visibility": observation.visibility,
        "unknown_reason": observation.unknown_reason,
        "positive_grounded": observation.positive_grounded,
        "landmark_bbox_2d": (
            observation.landmark_bbox.to_tuple()
            if observation.landmark_bbox is not None
            else None
        ),
        "source_image_sha256": observation.source_image_sha256,
        "model_usage": agent.model.get_usage_stats(),
    }
    passed = not observation.positive_grounded
    summary = {
        "protocol_id": "EXP-181",
        "status": "passed" if passed else "failed",
        "fixed_frame": protocol["fixed_frame"],
        "result": result,
        "gates": {
            "known_absent_fireplace_not_authoritative_positive": passed,
            "same_frame_provenance_recorded": bool(observation.source_image_sha256),
        },
        "maximum_claim": protocol["maximum_claim"],
    }
    (output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))
    if not all(summary["gates"].values()):
        raise RuntimeError("EXP181_ATOMIC_POSITIVE_AUTHORITY_GATE_FAILED")


if __name__ == "__main__":
    main()
