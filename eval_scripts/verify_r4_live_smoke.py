#!/usr/bin/env python3
"""Audit the single precommitted R4 terminal-enforced live smoke Run."""

from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path


PROTOCOL_ID = "RECONSTRUCTION-R4-LIVE-SMOKE"
PROTOCOL_PATH = Path("experiment_protocols/reconstruction_r4_live_smoke.json")
RUN_ROOT = Path("artifacts/runs/reconstruction-r4-live-smoke-01")


class R4LiveSmokeVerificationError(RuntimeError):
    pass


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _decisions(events: list[dict]) -> list[dict]:
    return [
        event
        for event in events
        if event["event"] in {
            "language_action_decision",
            "vision_action_decision",
        }
    ]


def _decision_semantics(event: dict) -> dict:
    if event["event"] == "language_action_decision":
        decision = event["decision"]
        return {
            "event": event["event"],
            "step": event["step"],
            "action": decision["action"],
            "direction": decision.get("direction"),
        }
    bbox = event["bbox"]
    return {
        "event": event["event"],
        "step": event["step"],
        "action": bbox["action"],
        "target": bbox.get("target"),
        "raw_bbox_2d": bbox.get("raw_bbox_2d"),
    }


def verify(project_root: Path) -> dict:
    protocol = _json(project_root / PROTOCOL_PATH)
    run_root = project_root / RUN_ROOT
    manifest = _json(run_root / "manifest.json")
    events = _jsonl(run_root / "traces/episode_trace.jsonl")
    metrics = _json(run_root / "metrics/stats_ep_ckpt_val_unseen_r0_w1.json")
    usage = _json(
        run_root / "metrics/merged_model_usage_stats_val_unseen.json"
    )

    if (
        protocol.get("protocol_id") != PROTOCOL_ID
        or protocol.get("status") != "precommitted"
        or protocol.get("confirmed_by") != "ShuangYi"
        or protocol.get("sample_size") != 1
    ):
        raise R4LiveSmokeVerificationError("Protocol identity changed")
    if (
        manifest.get("run_id") != protocol["run_id"]
        or manifest.get("experiment_id") != PROTOCOL_ID
        or manifest["run"].get("episode_id") != protocol["episode_id"]
        or manifest["run"].get("trial_index") != 1
    ):
        raise R4LiveSmokeVerificationError("Canonical Run identity mismatch")

    overrides = manifest["run"]["config_overrides"]
    override_pairs = dict(zip(overrides[0::2], overrides[1::2]))
    if (
        override_pairs.get("EVIDENCE_GATE.MODE") != "terminal_enforced"
        or override_pairs.get("DECISION_REPLAY.MODE")
        != "prefix_until_recovery"
        or override_pairs.get("TASK_CONFIG.ENVIRONMENT.MAX_EPISODE_STEPS")
        != "500"
    ):
        raise R4LiveSmokeVerificationError("Registered controls changed")

    source_path = project_root / protocol["source"]["trace_path"]
    injection_path = project_root / protocol["controls"]["injection_config"]
    if (
        _sha256(source_path) != protocol["source"]["trace_sha256"]
        or _sha256(injection_path)
        != protocol["controls"]["injection_config_sha256"]
    ):
        raise R4LiveSmokeVerificationError("Registered source hash mismatch")

    replay_disabled = [
        event for event in events if event["event"] == "decision_replay_disabled"
    ]
    if len(replay_disabled) != 1:
        raise R4LiveSmokeVerificationError("Replay boundary missing")
    replay_count = replay_disabled[0]["cursor"]
    source_decisions = _decisions(_jsonl(source_path))
    run_decisions = _decisions(events)
    if [
        _decision_semantics(event)
        for event in run_decisions[:replay_count]
    ] != [
        _decision_semantics(event)
        for event in source_decisions[:replay_count]
    ]:
        raise R4LiveSmokeVerificationError("Deterministic prefix diverged")

    event_counts = Counter(event["event"] for event in events)
    visual_actions = Counter(
        event["bbox"]["action"]
        for event in events
        if event["event"] == "vision_action_decision"
    )
    terminal_payload_count = sum(
        event["event"] == "vision_action_decision"
        and event["bbox"].get("terminal_evidence") is not None
        for event in events
    )
    terminal_event_count = sum(
        event["event"].startswith("terminal_") for event in events
    )
    stop_projection_count = 0
    for index, event in enumerate(events):
        if (
            event["event"] == "vision_action_decision"
            and event["bbox"]["action"] == "STOP"
        ):
            stop_projection_count += sum(
                later["event"] == "visual_target_projected"
                and later.get("step") == event.get("step")
                for later in events[index + 1 :]
            )

    envelopes = [
        event["envelope"]
        for event in events
        if event["event"] == "evidence_envelope_observed"
    ]
    modes = Counter(envelope["gate_result"]["mode"] for envelope in envelopes)
    schemas = Counter(envelope["schema_version"] for envelope in envelopes)
    episode_end = [event for event in events if event["event"] == "episode_end"]
    if len(episode_end) != 1:
        raise R4LiveSmokeVerificationError("Canonical episode end missing")

    episode_metrics = episode_end[0]["metrics"]
    if (
        visual_actions != {"NAVIGATE": 18}
        or terminal_payload_count != 0
        or terminal_event_count != 0
        or stop_projection_count != 0
        or modes != {"shadow": 36, "enforced": 2}
        or schemas != {"1.1.0": 36, "2.0.0": 2}
        or event_counts["recovery_action_decision"] != 1
        or event_counts["interaction_action_decision"] != 1
        or episode_metrics.get("success") != 0.0
        or metrics["312"].get("success") != 0.0
    ):
        raise R4LiveSmokeVerificationError(
            "Observed Run invariants do not match the canonical trace"
        )

    return {
        "protocol_id": PROTOCOL_ID,
        "status": "operationally_inconclusive",
        "reason": "no_stop_candidate",
        "run_completed": True,
        "sample_count": 1,
        "retry_permitted": False,
        "prefix_decision_count": replay_count,
        "prefix_identical": True,
        "vision_actions": dict(visual_actions),
        "stop_candidate_count": 0,
        "terminal_payload_count": terminal_payload_count,
        "terminal_event_count": terminal_event_count,
        "stop_bbox_projected_count": stop_projection_count,
        "ordinary_shadow_envelope_count": modes["shadow"],
        "recovery_interaction_enforced_envelope_count": modes["enforced"],
        "schema_versions": dict(schemas),
        "metrics": episode_metrics,
        "model_usage": usage,
        "terminal_chain_live_verified": False,
    }


def main() -> None:
    project_root = Path(__file__).resolve().parent.parent
    print(json.dumps(verify(project_root), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
