#!/usr/bin/env python3
"""Verify the precommitted R4 repair-6 live supported-STOP boundary."""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
PROTOCOL = ROOT / (
    "experiment_protocols/"
    "reconstruction_r4_positive_verification_loop_live_repair_6.json"
)


def _load_json(path):
    with path.open() as handle:
        return json.load(handle)


def verify():
    protocol = _load_json(PROTOCOL)
    run_id = protocol["run"]["run_id"]
    run_root = ROOT / "artifacts" / "runs" / run_id
    manifest = _load_json(run_root / "manifest.json")
    metrics = _load_json(
        run_root / "metrics" / "stats_ep_ckpt_val_unseen_r0_w1.json"
    )
    usage = _load_json(
        run_root
        / "metrics"
        / "model_usage_stats_val_unseen_r0_w1.json"
    )
    with (
        run_root / "traces" / "episode_trace.jsonl"
    ).open() as handle:
        events = [json.loads(line) for line in handle]
    console = (run_root / "logs" / "console.log").read_text()

    replayed = [
        event
        for event in events
        if event["event"] in {
            "language_action_decision",
            "vision_action_decision",
        }
        and "_decision_replay"
        in (
            event.get("decision")
            if event["event"] == "language_action_decision"
            else event.get("bbox")
        )
    ]
    stop_dispositions = [
        event
        for event in events
        if event["event"] == "enforced_gate_disposition"
        and event.get("candidate_action") == "STOP"
    ]
    occupancy_support = [
        event
        for event in events
        if event["event"] == "terminal_occupancy_context"
        and event["relation"] == "supports"
    ]
    live_language = [
        event
        for event in events
        if event["event"] == "language_action_decision"
        and event["step"] > 252
    ]
    final_todo = live_language[-1]["todo_list_after"][-1]
    terminal_evidence = [
        event
        for event in events
        if event["event"] == "terminal_evidence_recorded"
    ]
    episode_end = next(
        event for event in events if event["event"] == "episode_end"
    )

    assert manifest["run_id"] == run_id
    assert manifest["experiment_id"] == protocol["protocol_id"]
    assert len(replayed) == protocol["source"]["decision_count"]
    assert len(stop_dispositions) == 2
    assert stop_dispositions[0]["execution"]["disposition"] == "deferred"
    assert stop_dispositions[0]["support_status"] == "conflicting"
    assert occupancy_support
    assert occupancy_support[0]["reason"] == (
        "agent_cell_inside_persistent_footprint"
    )
    assert final_todo["status"] == "completed"
    assert console.count(
        "Retried LA after missing terminal state commit:"
    ) == 1
    assert terminal_evidence[-1]["aggregate_relation"] == "supports"
    assert stop_dispositions[-1]["support_status"] == "sufficient"
    assert stop_dispositions[-1]["execution"]["disposition"] == "executed"
    assert (
        stop_dispositions[-1]["execution"]["executed_action"]["action"]
        == "STOP"
    )
    assert (
        stop_dispositions[-1]["execution"]["executed_action"]["executor"]
        == "lavira_terminal_stop_boundary"
    )
    assert usage["total_calls"] <= protocol["run"][
        "provider_call_budget_after_handoff"
    ]
    assert episode_end["metrics"]["success"] == 1.0
    assert metrics["312"]["success"] == 1.0

    return {
        "protocol_id": protocol["protocol_id"],
        "run_id": run_id,
        "classification": "H1",
        "frozen_prefix": f"{len(replayed)}/{protocol['source']['decision_count']}",
        "first_stop": {
            "support_status": stop_dispositions[0]["support_status"],
            "disposition": stop_dispositions[0]["execution"]["disposition"],
        },
        "first_occupancy_support_step": occupancy_support[0]["step"],
        "la_commit_correction_count": 1,
        "final_todo_status": final_todo["status"],
        "later_stop": {
            "step": stop_dispositions[-1]["step"],
            "aggregate_relation": terminal_evidence[-1][
                "aggregate_relation"
            ],
            "support_status": stop_dispositions[-1]["support_status"],
            "disposition": stop_dispositions[-1]["execution"][
                "disposition"
            ],
            "executor": stop_dispositions[-1]["execution"][
                "executed_action"
            ]["executor"],
        },
        "provider_calls": usage["total_calls"],
        "episode_metrics": episode_end["metrics"],
        "canonical_artifacts_complete": True,
    }


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2, sort_keys=True))
