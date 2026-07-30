#!/usr/bin/env python3
"""Verify the precommitted R3 selective-enforcement parity Run."""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List

if __package__:
    from .verify_behavioral_baseline import (
        file_sha256,
        load_jsonl,
        verify_baseline,
    )
    from .verify_recovery_boundary import verify_model_usage
else:
    from verify_behavioral_baseline import (  # type: ignore
        file_sha256,
        load_jsonl,
        verify_baseline,
    )
    from verify_recovery_boundary import verify_model_usage  # type: ignore


PROTOCOL_ID = "RECONSTRUCTION-R3-PARITY"
RUN_ID = "reconstruction-r3-selective-enforcement-parity-01"
SOURCE_RUN_ID = "exp008-effective-loop-demo-02"
EPISODE_ID = "312"
PROTOCOL_PATH = Path(
    "experiment_protocols/"
    "reconstruction_r3_selective_enforcement_parity.json"
)
BASELINE_PATH = Path(
    "docs/reconstruction/exp008_behavioral_baseline_v2.json"
)
REPRESENTATION_TRACE_PATH = Path(
    "artifacts/runs/reconstruction-r2-recovery-boundary-03/"
    "traces/episode_trace.jsonl"
)
EXPECTED_KINDS = {
    "language_action": 12,
    "vision_action": 12,
    "recovery_action": 1,
    "interaction_action": 1,
}


class SelectiveEnforcementParityError(RuntimeError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SelectiveEnforcementParityError(message)


def event_records(
    records: Iterable[Dict[str, Any]],
    event: str,
) -> List[Dict[str, Any]]:
    return [record for record in records if record.get("event") == event]


def finalized_envelopes(
    records: Iterable[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    selected = [
        record["envelope"]
        for record in event_records(
            records,
            "evidence_envelope_finalized",
        )
    ]
    proposal_ids = [
        envelope["proposal"]["proposal_id"] for envelope in selected
    ]
    require(
        len(selected) == 26,
        f"Expected 26 finalized envelopes, got {len(selected)}",
    )
    require(
        len(set(proposal_ids)) == 26,
        "Finalized proposal IDs are not unique",
    )
    return selected


def action_signature(envelope: Dict[str, Any]) -> Dict[str, Any]:
    proposal = envelope["proposal"]
    return {
        "step": proposal["step"],
        "decision_kind": proposal["decision_kind"],
        "action": proposal["action"],
        "parameters": proposal["parameters"],
    }


def verify_trace_contract(
    *,
    records: List[Dict[str, Any]],
    representation_records: List[Dict[str, Any]],
) -> Dict[str, Any]:
    envelopes = finalized_envelopes(records)
    source_envelopes = finalized_envelopes(representation_records)
    proposals = [envelope["proposal"] for envelope in envelopes]
    kind_counts = Counter(
        proposal["decision_kind"] for proposal in proposals
    )
    require(
        dict(kind_counts) == EXPECTED_KINDS,
        f"DecisionKind counts changed: {dict(kind_counts)}",
    )

    schema_counts = Counter(
        envelope["schema_version"] for envelope in envelopes
    )
    mode_counts = Counter(
        envelope["gate_result"]["mode"] for envelope in envelopes
    )
    require(
        dict(schema_counts) == {"1.1.0": 24, "2.0.0": 2},
        f"Schema counts changed: {dict(schema_counts)}",
    )
    require(
        dict(mode_counts) == {"shadow": 24, "enforced": 2},
        f"Gate mode counts changed: {dict(mode_counts)}",
    )

    candidate_la_va = [
        action_signature(envelope)
        for envelope in envelopes
        if envelope["proposal"]["decision_kind"]
        in {"language_action", "vision_action"}
    ]
    source_la_va = [
        action_signature(envelope)
        for envelope in source_envelopes
        if envelope["proposal"]["decision_kind"]
        in {"language_action", "vision_action"}
    ]
    require(
        candidate_la_va == source_la_va,
        "LA/VA action identity or ordering diverged from Run-03",
    )

    applied_counts = Counter()
    disposition_counts = Counter()
    synthetic_movement_count = 0
    policy_error_count = 0
    for envelope in envelopes:
        proposal = envelope["proposal"]
        gate = envelope["gate_result"]
        kind = proposal["decision_kind"]
        if gate.get("recommendation_applied"):
            applied_counts[kind] += 1
        policy_error_count += sum(
            "policy_error" in reason
            for reason in gate.get("reason_codes", [])
        )

        if kind in {"language_action", "vision_action"}:
            require(
                gate["mode"] == "shadow"
                and gate["recommendation_applied"] is False
                and "execution" not in envelope,
                f"LA/VA gained authority: {proposal['proposal_id']}",
            )
            continue

        require(
            envelope["schema_version"] == "2.0.0"
            and gate["mode"] == "enforced"
            and gate["recommendation_applied"] is True,
            f"Boundary is not authoritative: {proposal['proposal_id']}",
        )
        execution = envelope.get("execution", {})
        disposition = execution.get("disposition")
        disposition_counts[disposition] += 1
        require(
            disposition == "executed",
            f"Parity candidate was not executed: {proposal['proposal_id']}",
        )
        executed = execution.get("executed_action", {})
        require(
            executed.get("proposal_id") == proposal["proposal_id"]
            and executed.get("action") == proposal["action"]
            and executed.get("parameters") == proposal["parameters"],
            f"Executed identity differs from candidate: "
            f"{proposal['proposal_id']}",
        )
        if executed.get("action", "").upper() == "NAVIGATE":
            synthetic_movement_count += 1

    require(
        dict(applied_counts)
        == {"recovery_action": 1, "interaction_action": 1},
        f"Applied authority counts changed: {dict(applied_counts)}",
    )
    require(
        dict(disposition_counts) == {"executed": 2},
        f"Disposition counts changed: {dict(disposition_counts)}",
    )
    require(
        synthetic_movement_count == 0,
        "Gate synthesized a movement action",
    )
    require(policy_error_count == 0, "Policy error recorded")

    enforced_records = event_records(
        records,
        "enforced_gate_disposition",
    )
    help_requests = event_records(records, "dialogue_help_requested")
    require(
        len(enforced_records) == 2,
        f"Expected two enforced disposition events, got "
        f"{len(enforced_records)}",
    )
    require(
        len(help_requests) == 1,
        f"Expected one provider request, got {len(help_requests)}",
    )
    ask_events = [
        record
        for record in enforced_records
        if record.get("gate_decision") == "ask"
        and record.get("recommendation_applied") is True
        and record.get("execution", {}).get("disposition") == "executed"
    ]
    require(len(ask_events) == 1, "Applied Ask event is not unique")
    ask = ask_events[0]
    request = help_requests[0]
    require(
        ask.get("proposal_id") == request.get("proposal_id"),
        "Provider request is not linked to the applied Ask",
    )
    require(
        records.index(ask) < records.index(request),
        "Provider was contacted before applied Ask authority",
    )

    return {
        "proposal_counts": dict(kind_counts),
        "schema_counts": dict(schema_counts),
        "mode_counts": dict(mode_counts),
        "applied_counts": dict(applied_counts),
        "disposition_counts": dict(disposition_counts),
        "exact_la_va_action_identity_count": len(candidate_la_va),
        "synthetic_movement_count": synthetic_movement_count,
        "provider_call_count": len(help_requests),
        "provider_calls_without_prior_applied_ask": 0,
        "policy_error_count": policy_error_count,
    }


def verify_protocol(project_root: Path) -> Dict[str, Any]:
    protocol_path = project_root / PROTOCOL_PATH
    require(protocol_path.is_file(), "R3.1 protocol is missing")
    protocol = json.loads(protocol_path.read_text(encoding="utf-8"))
    require(
        protocol.get("protocol_id") == PROTOCOL_ID
        and protocol.get("status") == "precommitted"
        and protocol.get("confirmed_by") == "ShuangYi",
        "R3.1 protocol is not precommitted",
    )
    candidate = protocol.get("candidate_run", {})
    require(
        candidate.get("run_id") == RUN_ID
        and candidate.get("trial_index") == 1
        and candidate.get("question_budget") == 3,
        "Candidate identity or clarification budget changed",
    )
    deviation = protocol.get("registered_source_deviation", {})
    require(
        deviation.get("source_value") == 4
        and deviation.get("candidate_value") == 3,
        "Registered source deviation changed",
    )
    registry = (
        project_root.parent / "experiments" / "registry.md"
    ).read_text(encoding="utf-8")
    require(
        "| RECONSTRUCTION-R3-PARITY |" in registry,
        "R3.1 is absent from the canonical registry",
    )
    return protocol


def verify_manifest(
    *,
    run_dir: Path,
    protocol: Dict[str, Any],
) -> Dict[str, Any]:
    manifest_path = run_dir / "manifest.json"
    require(manifest_path.is_file(), "Candidate manifest is missing")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    run = manifest.get("run", {})
    require(
        manifest.get("schema_version") == 2
        and manifest.get("run_id") == RUN_ID
        and manifest.get("experiment_id") == PROTOCOL_ID,
        "Candidate manifest identity changed",
    )
    require(
        str(run.get("episode_id")) == EPISODE_ID
        and run.get("protocol_id") == PROTOCOL_ID
        and run.get("trial_index") == 1
        and run.get("source_run_id") == SOURCE_RUN_ID,
        "Candidate Run metadata changed",
    )
    raw_overrides = run.get("config_overrides", [])
    overrides = {
        str(raw_overrides[index]): str(raw_overrides[index + 1])
        for index in range(0, len(raw_overrides), 2)
    }
    require(
        overrides.get("DIALOGUE_RECOVERY.MAX_QUESTIONS") == "3"
        and overrides.get("EVIDENCE_GATE.MODE")
        == "selective_enforced"
        and overrides.get("DECISION_REPLAY.MODE") == "full",
        "Registered runtime configuration changed",
    )
    require(
        manifest.get("source_provenance", {}).get("available") is True,
        "Candidate source provenance is unavailable",
    )
    return manifest


def verify_selective_enforcement_parity(
    *,
    run_dir: Path,
    project_root: Path,
) -> Dict[str, Any]:
    project_root = project_root.resolve()
    run_dir = (
        run_dir
        if run_dir.is_absolute()
        else project_root / run_dir
    ).resolve()
    protocol = verify_protocol(project_root)
    control = protocol["control"]
    representation_trace = project_root / REPRESENTATION_TRACE_PATH
    require(
        representation_trace.is_file()
        and file_sha256(representation_trace)
        == control["representation_source_trace_sha256"],
        "Frozen Run-03 representation source changed",
    )
    baseline_path = project_root / BASELINE_PATH
    require(
        file_sha256(baseline_path)
        == control["baseline_artifact_sha256"],
        "Frozen baseline artifact changed",
    )
    verify_manifest(run_dir=run_dir, protocol=protocol)
    trace_path = run_dir / "traces" / "episode_trace.jsonl"
    require(trace_path.is_file(), "Candidate trace is missing")
    records = load_jsonl(trace_path)
    representation_records = load_jsonl(representation_trace)
    verify_baseline(baseline_path, project_root, trace_path)
    report = verify_trace_contract(
        records=records,
        representation_records=representation_records,
    )
    usage = verify_model_usage(run_dir)
    report.update(
        {
            "run_id": RUN_ID,
            "protocol_id": PROTOCOL_ID,
            "behavior_signature": "exact",
            "terminal_metrics": "exact_full_dict",
            "model_calls": usage["total_calls"],
            "model_tokens": usage["total_tokens"],
            "status": "accepted",
        }
    )
    return report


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
    report = verify_selective_enforcement_parity(
        run_dir=args.run_dir,
        project_root=args.project_root,
    )
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
