#!/usr/bin/env python3
"""Verify the precommitted R3.3a live post-recovery smoke Run."""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from typing import Any

if __package__:
    from .compare_replay_pair import compare_pair, load_trace
    from .verify_behavioral_baseline import file_sha256
else:
    from compare_replay_pair import compare_pair, load_trace  # type: ignore
    from verify_behavioral_baseline import file_sha256  # type: ignore


PROTOCOL_ID = "RECONSTRUCTION-R3-LIVE-SMOKE"
RUN_ID = "reconstruction-r3-live-smoke-02"
EPISODE_ID = "312"
PROTOCOL_PATH = Path(
    "experiment_protocols/reconstruction_r3_live_smoke.json"
)


class R3LiveSmokeVerificationError(RuntimeError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise R3LiveSmokeVerificationError(message)


def events(records: list[dict[str, Any]], event: str) -> list[dict[str, Any]]:
    return [record for record in records if record.get("event") == event]


def overrides_from(manifest: dict[str, Any]) -> dict[str, str]:
    raw = manifest["run"]["config_overrides"]
    require(len(raw) % 2 == 0, "Manifest overrides are malformed")
    return {
        str(raw[index]): str(raw[index + 1])
        for index in range(0, len(raw), 2)
    }


def verify_r3_live_smoke(
    *,
    project_root: Path,
    run_dir: Path,
) -> dict[str, Any]:
    project_root = project_root.resolve()
    run_dir = (
        run_dir if run_dir.is_absolute() else project_root / run_dir
    ).resolve()

    protocol = json.loads(
        (project_root / PROTOCOL_PATH).read_text(encoding="utf-8")
    )
    require(
        protocol.get("protocol_id") == PROTOCOL_ID
        and protocol.get("status") == "precommitted"
        and protocol.get("confirmed_by") == "ShuangYi"
        and protocol.get("run_id") == RUN_ID
        and protocol.get("sample_size") == 1,
        "Protocol identity or precommitment changed",
    )
    history = protocol.get("execution_history", [])
    require(
        len(history) == 1
        and history[0].get("run_id")
        == "reconstruction-r3-live-smoke-01"
        and history[0].get("status")
        == "infrastructure_prelaunch_rejected"
        and history[0].get("scientific_sample") is False,
        "Rejected prelaunch candidate audit changed",
    )

    source = protocol["source"]
    source_trace = project_root / source["trace_path"]
    require(
        source_trace.is_file()
        and file_sha256(source_trace) == source["trace_sha256"],
        "Registered detector-only source trace changed",
    )

    manifest = json.loads(
        (run_dir / "manifest.json").read_text(encoding="utf-8")
    )
    run = manifest["run"]
    require(
        manifest.get("schema_version") == 2
        and manifest.get("run_id") == RUN_ID
        and manifest.get("experiment_id") == PROTOCOL_ID
        and str(run.get("episode_id")) == EPISODE_ID
        and run.get("protocol_id") == PROTOCOL_ID
        and run.get("trial_index") == 1
        and run.get("source_run_id") == source["run_id"],
        "Run manifest identity changed",
    )
    require(
        run.get("decision_replay_source_sha256") == source["trace_sha256"]
        and manifest.get("source_provenance", {}).get("available") is True,
        "Run source provenance is incomplete or changed",
    )
    overrides = overrides_from(manifest)
    expected_overrides = {
        "TASK_CONFIG.ENVIRONMENT.MAX_EPISODE_STEPS": "500",
        "DIALOGUE_RECOVERY.PROVIDER": "scripted",
        "DIALOGUE_RECOVERY.MAX_QUESTIONS": "3",
        "DECISION_REPLAY.MODE": "prefix_until_recovery",
        "EVIDENCE_GATE.MODE": "selective_enforced",
    }
    require(
        all(overrides.get(key) == value for key, value in expected_overrides.items()),
        "Registered runtime controls changed",
    )

    trace_path = run_dir / "traces" / "episode_trace.jsonl"
    require(trace_path.is_file(), "Episode trace is missing")
    records = load_trace(trace_path)
    comparison = compare_pair(load_trace(source_trace), records)
    require(
        comparison["prefix_identical"]
        and comparison["prefix_decisions_compared"] > 0
        and comparison["boundary_step"] == comparison["recovery_step"],
        "Deterministic prefix diverged or recovery boundary changed",
    )

    finalized = [
        record["envelope"]
        for record in events(records, "evidence_envelope_finalized")
    ]
    require(finalized, "No finalized Evidence Envelopes were produced")
    kind_counts = Counter(
        envelope["proposal"]["decision_kind"] for envelope in finalized
    )
    applied_counts: Counter[str] = Counter()
    policy_error_count = 0
    synthetic_movement_count = 0
    for envelope in finalized:
        proposal = envelope["proposal"]
        gate = envelope["gate_result"]
        kind = proposal["decision_kind"]
        policy_error_count += sum(
            "policy_error" in reason
            for reason in gate.get("reason_codes", [])
        )
        if gate.get("recommendation_applied"):
            applied_counts[kind] += 1
        if kind in {"language_action", "vision_action"}:
            require(
                envelope["schema_version"] == "1.1.0"
                and gate["mode"] == "shadow"
                and gate["recommendation_applied"] is False
                and "execution" not in envelope,
                f"LA/VA gained authority: {proposal['proposal_id']}",
            )
            continue
        require(
            kind in {"recovery_action", "interaction_action"}
            and envelope["schema_version"] == "2.0.0"
            and gate["mode"] == "enforced"
            and gate["recommendation_applied"] is True
            and envelope.get("execution", {}).get("disposition") == "executed",
            f"Boundary side effect lacked executed authority: "
            f"{proposal['proposal_id']}",
        )
        executed = envelope["execution"]["executed_action"]
        require(
            executed.get("proposal_id") == proposal["proposal_id"]
            and executed.get("action") == proposal["action"]
            and executed.get("parameters") == proposal["parameters"],
            f"Executed action identity changed: {proposal['proposal_id']}",
        )
        synthetic_movement_count += (
            executed.get("action", "").upper() == "NAVIGATE"
        )

    require(
        dict(applied_counts)
        == {"recovery_action": 1, "interaction_action": 1},
        f"Applied authority counts changed: {dict(applied_counts)}",
    )
    require(
        synthetic_movement_count == 0 and policy_error_count == 0,
        "Synthetic movement or policy error was recorded",
    )

    dispositions = events(records, "enforced_gate_disposition")
    requests = events(records, "dialogue_help_requested")
    require(
        len(dispositions) == 2 and len(requests) == 1,
        "Boundary disposition/provider counts changed",
    )
    applied_asks = [
        record
        for record in dispositions
        if record.get("gate_decision") == "ask"
        and record.get("recommendation_applied") is True
        and record.get("execution", {}).get("disposition") == "executed"
    ]
    require(len(applied_asks) == 1, "Applied Ask is not unique")
    require(
        applied_asks[0].get("proposal_id") == requests[0].get("proposal_id")
        and records.index(applied_asks[0]) < records.index(requests[0]),
        "Provider contact did not follow its applied Ask",
    )

    ends = events(records, "episode_end")
    require(len(ends) == 1, "Terminal episode metrics are missing or duplicated")
    metrics = ends[0].get("metrics", {})
    required_metrics = {
        "steps_taken",
        "distance_to_goal",
        "success",
        "oracle_success",
        "path_length",
        "spl",
        "ndtw",
        "sdtw",
    }
    require(
        required_metrics.issubset(metrics)
        and all(metrics[key] is not None for key in required_metrics),
        "Terminal metric dictionary is incomplete",
    )
    usage_path = (
        run_dir
        / "metrics"
        / "merged_model_usage_stats_val_unseen.json"
    )
    require(usage_path.is_file(), "Merged model-usage artifact is missing")
    usage = json.loads(usage_path.read_text(encoding="utf-8"))
    require(
        usage.get("total_calls", 0) > 0
        and usage.get("total_tokens", 0) > 0
        and usage.get("num_processes") == 1
        and usage.get("la", {}).get("calls", 0) > 0
        and usage.get("va", {}).get("calls", 0) > 0,
        "Live post-recovery LA/VA model usage is incomplete",
    )

    live_proposals = [
        envelope["proposal"]
        for envelope in finalized
        if envelope["proposal"]["decision_kind"]
        in {"language_action", "vision_action"}
        and envelope["proposal"].get("producer") == "existing_lavira"
    ]
    require(live_proposals, "No live post-recovery LA/VA proposal was produced")

    return {
        "protocol_id": PROTOCOL_ID,
        "run_id": RUN_ID,
        "status": "accepted_operational_smoke",
        "scientific_sample_count": 1,
        "prelaunch_rejected_run_count": 1,
        "prefix_identical": True,
        "prefix_decisions_compared": comparison["prefix_decisions_compared"],
        "recovery_boundary_step": comparison["boundary_step"],
        "proposal_counts": dict(kind_counts),
        "applied_counts": dict(applied_counts),
        "live_la_va_proposal_count": len(live_proposals),
        "provider_call_count": len(requests),
        "provider_calls_without_prior_applied_ask": 0,
        "synthetic_movement_count": synthetic_movement_count,
        "policy_error_count": policy_error_count,
        "model_calls": usage["total_calls"],
        "model_tokens": usage["total_tokens"],
        "terminal_metrics": metrics,
        "navigation_success": bool(metrics["success"]),
        "claim_scope": (
            "one auditable live post-recovery operational Run; "
            "no navigation-benefit or robustness claim"
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--project-root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
    )
    parser.add_argument(
        "--run-dir",
        type=Path,
        default=Path("artifacts/runs") / RUN_ID,
    )
    args = parser.parse_args()
    report = verify_r3_live_smoke(
        project_root=args.project_root,
        run_dir=args.run_dir,
    )
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
