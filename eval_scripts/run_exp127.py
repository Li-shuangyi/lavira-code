#!/usr/bin/env python3
"""Controlled vision-source availability gate for When-to-Ask evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from unittest.mock import Mock

import numpy as np

from eval_scripts.exp009_common import ROOT
from vlnce_baselines.evidence.vision_observation_quality import (
    VisionObservationQualityTracker,
    vision_unknown_contract_error,
)
from vlnce_baselines.injection.landmark_not_observed_detector import (
    LandmarkNotObservedDetector,
)
from vlnce_baselines.lavira_main import VLMReasoningAgent


PROTOCOL_PATH = Path(os.environ.get(
    "MIS_VLN_PROTOCOL_PATH",
    ROOT / "experiment_protocols/exp127_vision_source_availability_controlled.json",
))


def fingerprint(protocol: dict) -> str:
    digest = hashlib.sha256()
    for relative in protocol["code_snapshot"]["files"]:
        digest.update(relative.encode())
        digest.update((ROOT / relative).read_bytes())
    return digest.hexdigest()


def agent_with_outputs(*outputs: str) -> VLMReasoningAgent:
    agent = VLMReasoningAgent.__new__(VLMReasoningAgent)
    agent.decision_replay = None
    agent.model = Mock()
    agent.model.generate.side_effect = outputs
    agent.img_to_base64 = Mock(return_value="image")
    agent._bbox_coordinate_instruction = Mock(return_value="pixels")
    agent.va_bbox_format = "pixels"
    agent.visualizer = Mock()
    return agent


def query(agent: VLMReasoningAgent) -> dict:
    return agent.query_llm(
        instruction="find the red sofa",
        visited_targets=[{}],
        rgb_image=np.zeros((8, 8, 3), dtype=np.uint8),
        width=8,
        height=8,
        current_step=1,
        expected_landmark="red sofa",
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts-dir", type=Path, default=ROOT / "artifacts")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    if fingerprint(protocol) != protocol["code_snapshot"]["sha256"]:
        raise RuntimeError("EXP127_CODE_SNAPSHOT_MISMATCH")
    if args.dry_run:
        print(json.dumps({"protocol_id": protocol["protocol_id"], "status": "ready"}))
        return
    root = args.artifacts_dir / "experiments" / protocol["protocol_id"]
    if root.exists():
        raise RuntimeError("EXP127_ARTIFACT_ALREADY_EXISTS")
    root.mkdir(parents=True)
    (root / "protocol.json").write_text(
        json.dumps(protocol, indent=2) + "\n", encoding="utf-8"
    )

    repaired_agent = agent_with_outputs(
        "not json",
        '{"action":"NAVIGATE","bbox_2d":[0,0,4,4],"target":"door",'
        '"expected_landmark_visibility":"unknown",'
        '"expected_landmark_unknown_reason":"not_testable"}',
    )
    repaired = query(repaired_agent)
    exhausted_agent = agent_with_outputs("not json", "still not json")
    exhausted = query(exhausted_agent)

    tracker = VisionObservationQualityTracker(3)
    qualities = [
        tracker.observe({
            "expected_landmark_visibility": "unknown",
            "expected_landmark_unknown_reason": reason,
        })
        for reason in ("parse_failure", "not_testable", "ambiguous")
    ]
    unavailable_context = tracker.prompt_context()
    detector = LandmarkNotObservedDetector("red sofa")
    neutral = detector.observe(
        exhausted["expected_landmark_visibility"], "vision_frame", "0"
    )
    recovered = tracker.observe({
        "expected_landmark_visibility": "not_observed"
    })
    negative = detector.observe("not_observed", "vision_frame", "1")

    records = [
        {
            "scenario": "same_frame_parse_repair",
            "calls": repaired_agent.model.generate.call_count,
            "result": repaired,
            "gates": {
                "exactly_one_repair": repaired_agent.model.generate.call_count == 2,
                "classified_not_testable": repaired.get(
                    "expected_landmark_unknown_reason"
                ) == "not_testable",
                "contract_valid": vision_unknown_contract_error(
                    repaired, expected_landmark="red sofa"
                ) is None,
            },
        },
        {
            "scenario": "parse_repair_exhausted",
            "calls": exhausted_agent.model.generate.call_count,
            "result": exhausted,
            "gates": {
                "bounded_to_one_repair": exhausted_agent.model.generate.call_count == 2,
                "classified_parse_failure": exhausted.get(
                    "expected_landmark_unknown_reason"
                ) == "parse_failure",
                "neutral_to_quorum": neutral.negative_evidence_count == 0,
            },
        },
        {
            "scenario": "indeterminate_viewpoint_and_unavailable",
            "qualities": [quality.trace_metadata() for quality in qualities],
            "prompt_context": unavailable_context,
            "gates": {
                "all_request_new_viewpoint": all(
                    quality.requires_new_viewpoint for quality in qualities
                ),
                "unavailable_after_three": qualities[-1].source_unavailable,
                "unavailable_edge_once": sum(
                    quality.newly_source_unavailable for quality in qualities
                ) == 1,
                "prompt_requires_different_view": (
                    "different" in (unavailable_context or "")
                ),
                "prompt_forbids_negative_conversion": (
                    "do not treat" in (unavailable_context or "")
                ),
            },
        },
        {
            "scenario": "determinate_recovery",
            "quality": recovered.trace_metadata(),
            "negative_evidence_count": negative.negative_evidence_count,
            "gates": {
                "availability_restored": (
                    recovered.determinate
                    and not recovered.source_unavailable
                    and recovered.consecutive_indeterminate == 0
                ),
                "only_determinate_counts": negative.negative_evidence_count == 1,
            },
        },
    ]
    passed = all(all(record["gates"].values()) for record in records)
    (root / "trials.jsonl").write_text(
        "".join(json.dumps(record) + "\n" for record in records),
        encoding="utf-8",
    )
    summary = {
        "protocol_id": protocol["protocol_id"],
        "status": "passed" if passed else "failed",
        "records": records,
        "maximum_claim": protocol["maximum_claim"],
    }
    (root / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))
    if not passed:
        raise RuntimeError("EXP127_VISION_SOURCE_CONTROLLED_GATE_FAILED")


if __name__ == "__main__":
    main()
