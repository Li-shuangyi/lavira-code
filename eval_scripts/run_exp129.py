#!/usr/bin/env python3
"""Controlled gate for bounded atomic landmark verification."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from unittest.mock import Mock

import numpy as np

from eval_scripts.exp009_common import ROOT
from vlnce_baselines.control import CanonicalTaskStateStore
from vlnce_baselines.evidence.atomic_landmark_observation import (
    AtomicLandmarkObservationError,
    parse_atomic_landmark_observation,
)
from vlnce_baselines.workflows.visual_reobservation_workflow import (
    VisualReobservationWorkflow,
)
from vlnce_baselines.lavira_main import VLMReasoningAgent


PROTOCOL_PATH = Path(os.environ.get(
    "MIS_VLN_PROTOCOL_PATH",
    ROOT / "experiment_protocols/exp129_bounded_atomic_visual_controlled.json",
))


def fingerprint(protocol: dict) -> str:
    digest = hashlib.sha256()
    for relative in protocol["code_snapshot"]["files"]:
        digest.update(relative.encode())
        digest.update((ROOT / relative).read_bytes())
    return digest.hexdigest()


def make_workflow():
    store = CanonicalTaskStateStore()
    store.start_episode("129", "Enter the bathroom and find the table")
    store.install_todos([
        {"content": "Enter the bathroom", "status": "completed", "result": "inside"},
        {"content": "Find the table", "status": "pending", "result": ""},
    ])
    workflow = VisualReobservationWorkflow(store)
    workflow.start("table", "bathroom")
    return store, workflow


def observe(workflow, store, heading, position=(10, 20)):
    workflow.record_observation(
        position_bucket=position,
        heading_sector=heading,
        spatial_revision=store.state.spatial_revision,
        visibility="unknown",
        unknown_reason="not_testable",
        frame_id=f"{position}:{heading}",
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts-dir", type=Path, default=ROOT / "artifacts")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    if fingerprint(protocol) != protocol["code_snapshot"]["sha256"]:
        raise RuntimeError("EXP129_CODE_SNAPSHOT_MISMATCH")
    if args.dry_run:
        print(json.dumps({"protocol_id": protocol["protocol_id"], "status": "ready"}))
        return
    root = args.artifacts_dir / "experiments" / protocol["protocol_id"]
    if root.exists():
        raise RuntimeError("EXP129_ARTIFACT_ALREADY_EXISTS")
    root.mkdir(parents=True)
    (root / "protocol.json").write_text(
        json.dumps(protocol, indent=2) + "\n", encoding="utf-8"
    )

    authority_rejected = False
    try:
        parse_atomic_landmark_observation({
            "visibility": "not_observed", "unknown_reason": None,
            "reasoning": "No table in this visible sector.",
            "action": "NAVIGATE",
        })
    except AtomicLandmarkObservationError:
        authority_rejected = True

    agent = VLMReasoningAgent.__new__(VLMReasoningAgent)
    agent.model = Mock()
    agent.model.generate.side_effect = ["invalid", "not_observed"]
    agent.img_to_base64 = Mock(return_value="image")
    atomic_result = agent.query_atomic_landmark_observation(
        rgb_image=np.zeros((8, 8, 3), dtype=np.uint8),
        landmark="table",
        search_region="bathroom",
        heading_sector="forward",
    )

    store, workflow = make_workflow()
    route_before = store.state.route_version
    for heading in workflow.HEADINGS:
        observe(workflow, store, heading)
    observe(workflow, store, "forward")
    request = workflow.next_request(position_bucket=(10, 20))
    same_position_rejected = not workflow.accept_pending_position(
        position_bucket=(10, 20)
    )
    new_position_accepted = workflow.accept_pending_position(
        position_bucket=(11, 20)
    )
    for heading in workflow.HEADINGS:
        observe(workflow, store, heading, position=(11, 20))
    exhausted = workflow.next_request(position_bucket=(11, 20))

    records = [
        {
            "scenario": "atomic_authority_boundary",
            "gates": {
                "navigation_authority_rejected": authority_rejected,
                "single_token_repaired_once": (
                    agent.model.generate.call_count == 2
                    and atomic_result.visibility == "not_observed"
                ),
            },
        },
        {
            "scenario": "panorama_deduplication",
            "observation_count": len(store.state.visual_coverage_observations),
            "gates": {
                "four_headings_before_extra_position": request.kind == "local_next_best_view",
                "duplicate_not_independent": len(store.state.visual_coverage_observations) == 8,
            },
        },
        {
            "scenario": "bounded_new_position",
            "request": request.__dict__,
            "terminal_request": exhausted.__dict__,
            "gates": {
                "same_position_not_accepted": same_position_rejected,
                "one_new_position_accepted": new_position_accepted,
                "extra_position_budget_consumed": store.state.visual_coverage_extra_position_used,
                "then_exhausted": exhausted.kind == "exhausted",
                "semantic_route_unchanged": store.state.route_version == route_before,
            },
        },
    ]
    passed = all(all(record["gates"].values()) for record in records)
    (root / "trials.jsonl").write_text(
        "".join(json.dumps(record) + "\n" for record in records), encoding="utf-8"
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
        raise RuntimeError("EXP129_BOUNDED_ATOMIC_VISUAL_GATE_FAILED")


if __name__ == "__main__":
    main()
