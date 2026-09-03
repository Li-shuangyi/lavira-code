#!/usr/bin/env python3
"""Run paired negative/positive crop-verification controls for EXP-186."""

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

PROTOCOL_PATH = ROOT / "experiment_protocols/exp186_padded_crop_paired_control.json"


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
        raise RuntimeError("EXP186_CODE_SNAPSHOT_MISMATCH")
    for frame in protocol["fixed_frames"]:
        path = ROOT / frame["path"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != frame["png_sha256"]:
            raise RuntimeError("EXP186_FIXED_FRAME_MISMATCH")
    if args.dry_run:
        print(json.dumps({"protocol_id": "EXP-186", "status": "ready"}))
        return
    required = ("LA_API_KEY", "LA_BASE_URL", "LA_MODEL_NAME", "VA_API_KEY", "VA_BASE_URL", "VA_MODEL_NAME")
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise RuntimeError(f"missing required environment: {missing}")
    output_dir = args.artifacts_dir / "experiments" / "EXP-186"
    if output_dir.exists():
        raise RuntimeError("EXP186_ARTIFACT_ALREADY_EXISTS")
    output_dir.mkdir(parents=True)
    (output_dir / "protocol.json").write_text(json.dumps(protocol, indent=2) + "\n", encoding="utf-8")
    agent = VLMReasoningAgent.__new__(VLMReasoningAgent)
    agent.model = LaViRA_API(
        la_model_name=os.environ["LA_MODEL_NAME"], la_api_key=os.environ["LA_API_KEY"], la_base_url=os.environ["LA_BASE_URL"],
        va_model_name=os.environ["VA_MODEL_NAME"], va_api_key=os.environ["VA_API_KEY"], va_base_url=os.environ["VA_BASE_URL"],
    )
    results = []
    for frame in protocol["fixed_frames"]:
        with Image.open(ROOT / frame["path"]) as source:
            rgb = np.asarray(source.convert("RGB"))
        observation = agent.query_atomic_landmark_observation(
            rgb_image=rgb, landmark=frame["landmark"], search_region=frame["search_region"], heading_sector=frame["heading_sector"]
        )
        results.append({
            "case": frame["case"],
            "visibility": observation.visibility,
            "unknown_reason": observation.unknown_reason,
            "positive_grounded": observation.positive_grounded,
            "positive_semantically_verified": observation.positive_semantically_verified,
            "proposed_landmark_bbox_2d": observation.landmark_bbox.to_tuple() if observation.landmark_bbox else None,
            "positive_verification_status": observation.positive_verification_status,
            "source_image_sha256": observation.source_image_sha256,
            "crop_image_sha256": observation.crop_image_sha256,
        })
    by_case = {item["case"]: item for item in results}
    gates = {
        "known_negative_rejected": not by_case["known_negative"]["positive_grounded"],
        "known_negative_ambiguous": by_case["known_negative"]["unknown_reason"] == "ambiguous",
        "known_positive_authorized": by_case["known_positive"]["positive_grounded"],
        "known_positive_crop_confirmed": by_case["known_positive"]["positive_verification_status"] == "confirmed",
    }
    summary = {
        "protocol_id": "EXP-186",
        "status": "passed" if all(gates.values()) else "failed",
        "padding_fraction_per_side": 0.25,
        "results": results,
        "gates": gates,
        "model_usage": agent.model.get_usage_stats(),
        "maximum_claim": protocol["maximum_claim"],
    }
    (output_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    if not all(gates.values()):
        raise RuntimeError("EXP186_PADDED_CROP_PAIRED_GATE_FAILED")


if __name__ == "__main__":
    main()
