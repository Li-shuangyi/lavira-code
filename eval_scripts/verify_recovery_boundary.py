#!/usr/bin/env python3
"""Verify the pre-registered R2 recovery/interaction boundary Run."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List

if __package__:
    from .verify_behavioral_baseline import (
        file_sha256,
        load_jsonl,
        verify_baseline,
    )
else:
    from verify_behavioral_baseline import (  # type: ignore
        file_sha256,
        load_jsonl,
        verify_baseline,
    )


EXPECTED_RUN_ID = "reconstruction-r2-recovery-boundary-03"
EXPECTED_PROTOCOL_ID = "RECONSTRUCTION-R2"
EXPECTED_TRIAL_INDEX = 5
EXPECTED_SOURCE_RUN_ID = "exp008-effective-loop-demo-02"
EXPECTED_EPISODE_ID = "312"
EXPECTED_PROTOCOL_PATH = Path(
    "experiment_protocols/reconstruction_r2_recovery_boundary.json"
)
EXPECTED_BASELINE_PATH = Path(
    "docs/reconstruction/exp008_behavioral_baseline_v2.json"
)
EXPECTED_DECISION_KINDS = {
    "language_action": 12,
    "vision_action": 12,
    "recovery_action": 1,
    "interaction_action": 1,
}
EXPECTED_GATE_DECISIONS = {
    "allow": 12,
    "gather_evidence": 12,
    "suspicious": 1,
    "ask": 1,
}
EXPECTED_ALLOW_STEPS = {
    "language_action": {12, 48, 77, 173, 180, 211},
    "vision_action": {18, 51, 78, 172, 179, 181},
}
EXPECTED_GATHER_STEPS = {
    "language_action": {81, 85, 116, 128, 157, 169},
    "vision_action": {82, 86, 119, 129, 160, 212},
}
EXPECTED_CONFIG_OVERRIDES = {
    "TASK_CONFIG.ENVIRONMENT.MAX_EPISODE_STEPS": "500",
    "INJECTION.ENABLED": "True",
    "INJECTION.CONFIG_PATH": (
        "injection_configs/episode_312_incorrect_landmark.json"
    ),
    "LANDMARK_NOT_OBSERVED.ENABLED": "True",
    "LANDMARK_MISMATCH_RECOVERY.ENABLED": "True",
    "DIALOGUE_RECOVERY.ENABLED": "True",
    "DIALOGUE_RECOVERY.PROVIDER": "scripted",
    "DIALOGUE_RECOVERY.MAX_QUESTIONS": "4",
    "DECISION_REPLAY.ENABLED": "True",
    "DECISION_REPLAY.TRACE_PATH": (
        "artifacts/runs/exp008-effective-loop-demo-02/"
        "traces/episode_trace.jsonl"
    ),
    "DECISION_REPLAY.MODE": "full",
    "EVIDENCE_GATE.MODE": "shadow",
}
EXPECTED_AGGREGATE_THRESHOLDS = {
    "minimum_observations": 3,
    "minimum_sources": 2,
    "minimum_locations": 2,
}
QUERY_FLAGS = (
    "necessary",
    "answerable",
    "grounded",
    "useful_for_execution",
)


class RecoveryBoundaryVerificationError(RuntimeError):
    """Raised when a recovery-boundary invariant is violated."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RecoveryBoundaryVerificationError(message)


def records_for(
    records: Iterable[Dict[str, Any]],
    event: str,
) -> List[Dict[str, Any]]:
    return [record for record in records if record.get("event") == event]


def unique_record(
    records: Iterable[Dict[str, Any]],
    *,
    description: str,
    predicate,
) -> Dict[str, Any]:
    matches = [record for record in records if predicate(record)]
    require(
        len(matches) == 1,
        f"Expected one {description}, got {len(matches)}",
    )
    return matches[0]


def unique_map(
    records: Iterable[Dict[str, Any]],
    *,
    description: str,
    key,
) -> Dict[str, Dict[str, Any]]:
    selected = list(records)
    mapped = {str(key(record)): record for record in selected}
    require(
        all(key(record) not in (None, "") for record in selected),
        f"{description} contains an empty identity",
    )
    require(
        len(mapped) == len(selected),
        f"{description} identities are not unique",
    )
    return mapped


def record_index(
    records: List[Dict[str, Any]],
    target: Dict[str, Any],
) -> int:
    return next(
        index
        for index, record in enumerate(records)
        if record is target
    )


def resolved_path(project_root: Path, candidate: Any) -> Path:
    path = Path(candidate)
    return path if path.is_absolute() else project_root / path


def canonical_sha256(value: Dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(
            value,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()


def expected_recommendation_matches_actual(
    proposal: Dict[str, Any],
    recommendation: str,
) -> bool:
    kind = proposal["decision_kind"]
    action = proposal["action"].upper()
    if (
        kind == "recovery_action"
        and action == "ACTIVATE_INSTRUCTION_MISMATCH_RECOVERY"
    ):
        return recommendation == "suspicious"
    if (
        kind == "interaction_action"
        and action == "REQUEST_HUMAN_CLARIFICATION"
    ):
        return recommendation == "ask"
    if (
        kind == "interaction_action"
        and action == "SKIP_HUMAN_CLARIFICATION"
    ):
        return recommendation == "allow"
    return recommendation == "allow"


def verify_source_provenance(
    *,
    provenance: Dict[str, Any],
    manifest: Dict[str, Any],
    project_root: Path,
) -> Dict[str, Any]:
    require(
        provenance.get("available") is True,
        "Run source provenance is unavailable",
    )
    require(
        provenance.get("git_dirty") is True,
        "Run-03 was pre-registered against the reviewed dirty worktree",
    )
    status_path = resolved_path(
        project_root,
        provenance.get("worktree_status_path", ""),
    )
    diff_path = resolved_path(
        project_root,
        provenance.get("tracked_diff_path", ""),
    )
    require(status_path.is_file(), "Worktree status snapshot is missing")
    require(diff_path.is_file(), "Tracked worktree patch is missing")
    require(
        file_sha256(status_path)
        == provenance.get("worktree_status_sha256"),
        "Worktree status snapshot hash changed",
    )
    require(
        file_sha256(diff_path)
        == provenance.get("tracked_diff_sha256"),
        "Tracked worktree patch hash changed",
    )

    untracked_identity = []
    seen_paths = set()
    for item in provenance.get("untracked_files", []):
        relative_path = item.get("path")
        require(
            isinstance(relative_path, str) and relative_path,
            "Untracked source path is invalid",
        )
        require(
            relative_path not in seen_paths,
            f"Duplicate untracked source: {relative_path}",
        )
        seen_paths.add(relative_path)
        snapshot_path = resolved_path(
            project_root,
            item.get("snapshot_path", ""),
        )
        require(
            snapshot_path.is_file(),
            f"Untracked source snapshot missing: {relative_path}",
        )
        require(
            file_sha256(snapshot_path) == item.get("sha256"),
            f"Untracked source snapshot hash changed: {relative_path}",
        )
        untracked_identity.append(
            {
                "path": relative_path,
                "sha256": item["sha256"],
            }
        )
    require(
        "vlnce_baselines/evidence/shadow_decision_gate.py" in seen_paths,
        "Run-03 source snapshot omits the untracked Shadow Gate",
    )
    require(
        "eval_scripts/verify_recovery_boundary.py" in seen_paths,
        "Run-03 source snapshot omits its verifier",
    )
    unsnapshotted = set(
        provenance.get("unsnapshotted_untracked_entries", [])
    )
    require(
        unsnapshotted.issubset({"third_party/"}),
        f"Unexpected unsnapshotted worktree entries: {sorted(unsnapshotted)}",
    )
    identity = {
        "git_commit": manifest.get("git_commit"),
        "tracked_diff_sha256": provenance["tracked_diff_sha256"],
        "untracked_files": untracked_identity,
    }
    require(
        canonical_sha256(identity)
        == provenance.get("source_state_sha256"),
        "Source-state identity hash is invalid",
    )
    return {
        "source_state_sha256": provenance["source_state_sha256"],
        "untracked_sha256_by_path": {
            item["path"]: item["sha256"]
            for item in provenance.get("untracked_files", [])
        },
    }


def verify_registered_protocol(
    *,
    project_root: Path,
    baseline_path: Path,
) -> Dict[str, Any]:
    protocol_path = project_root / EXPECTED_PROTOCOL_PATH
    require(
        protocol_path.is_file(),
        f"Registered protocol not found: {protocol_path}",
    )
    protocol = json.loads(protocol_path.read_text(encoding="utf-8"))
    require(
        protocol.get("protocol_id") == EXPECTED_PROTOCOL_ID
        and protocol.get("status") == "precommitted"
        and protocol.get("confirmed_by") == "ShuangYi",
        "RECONSTRUCTION-R2 protocol is not precommitted",
    )
    candidate = protocol.get("candidate_run", {})
    require(
        candidate.get("run_id") == EXPECTED_RUN_ID
        and candidate.get("trial_index") == EXPECTED_TRIAL_INDEX
        and candidate.get("replay_mode") == "full"
        and candidate.get("artifact_path")
        == f"artifacts/runs/{EXPECTED_RUN_ID}/",
        "Registered candidate Run identity changed",
    )
    control = protocol.get("control", {})
    baseline_relative = baseline_path.relative_to(project_root)
    require(
        control.get("source_run_id") == EXPECTED_SOURCE_RUN_ID
        and control.get("source_trace_sha256")
        == "09f53350f081de9c6659e6a0df32091b27a79968aceab5b1421207e812dc2678"
        and control.get("baseline_artifact")
        == baseline_relative.as_posix()
        and control.get("baseline_correction_strategy")
        == "versioned_corrected_revision",
        "Registered control/baseline identity changed",
    )
    treatment = protocol.get("treatment", {})
    require(
        treatment.get("gate_mode") == "shadow"
        and treatment.get("recommendation_applied") is False
        and treatment.get("legacy_runtime_action_mutation") is False,
        "Registered treatment boundary changed",
    )
    primary = protocol.get("primary_acceptance", {})
    require(
        primary.get("proposal_counts") == EXPECTED_DECISION_KINDS
        and primary.get("gate_counts") == EXPECTED_GATE_DECISIONS
        and primary.get("schema_counts")
        == {"1.1.0": 24, "1.2.0": 2},
        "Registered primary counts changed",
    )
    predecessors = {
        item.get("run_id"): item.get("status")
        for item in protocol.get("diagnostic_predecessors", [])
    }
    require(
        predecessors
        == {
            "reconstruction-r2-recovery-boundary-01": "incomplete",
            "reconstruction-r2-recovery-boundary-02": (
                "diagnostic_rejected"
            ),
        },
        "Diagnostic predecessor registration changed",
    )
    registry_path = project_root.parent / "experiments" / "registry.md"
    require(registry_path.is_file(), "Canonical experiment registry missing")
    registry = registry_path.read_text(encoding="utf-8")
    require(
        "| RECONSTRUCTION-R2 |" in registry
        and EXPECTED_PROTOCOL_PATH.as_posix() in registry,
        "RECONSTRUCTION-R2 is absent from the canonical registry",
    )
    return {
        "protocol_sha256": file_sha256(protocol_path),
        "protocol_relative_path": EXPECTED_PROTOCOL_PATH.as_posix(),
        "baseline_relative_path": baseline_relative.as_posix(),
    }


def verify_manifest(
    *,
    run_dir: Path,
    project_root: Path,
    baseline: Dict[str, Any],
    registered_protocol: Dict[str, Any],
) -> Dict[str, Any]:
    manifest_path = run_dir / "manifest.json"
    require(manifest_path.is_file(), f"Manifest not found: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    require(manifest.get("schema_version") == 2, "Manifest schema changed")
    require(
        manifest.get("run_id") == EXPECTED_RUN_ID
        and run_dir.name == EXPECTED_RUN_ID,
        f"Unexpected Run ID: {manifest.get('run_id')}",
    )
    require(
        manifest.get("experiment_id") == EXPECTED_PROTOCOL_ID,
        f"Unexpected Experiment ID: {manifest.get('experiment_id')}",
    )
    run = manifest.get("run", {})
    require(run.get("run_type") == "eval", "Run type is not eval")
    require(
        str(run.get("episode_id")) == EXPECTED_EPISODE_ID,
        f"Unexpected episode: {run.get('episode_id')}",
    )
    require(
        run.get("protocol_id") == EXPECTED_PROTOCOL_ID,
        f"Unexpected protocol: {run.get('protocol_id')}",
    )
    require(
        run.get("trial_index") == EXPECTED_TRIAL_INDEX,
        f"Unexpected trial index: {run.get('trial_index')}",
    )
    require(
        run.get("source_run_id") == EXPECTED_SOURCE_RUN_ID,
        f"Unexpected source Run: {run.get('source_run_id')}",
    )
    require(
        run.get("decision_replay_source")
        == EXPECTED_CONFIG_OVERRIDES["DECISION_REPLAY.TRACE_PATH"],
        "Decision replay source path changed",
    )
    require(
        run.get("decision_replay_source_sha256")
        == baseline["source_trace_sha256"],
        "Decision replay source hash changed",
    )
    require(
        run.get("injection_config")
        == EXPECTED_CONFIG_OVERRIDES["INJECTION.CONFIG_PATH"],
        "Injection config path changed",
    )
    injection_path = resolved_path(
        project_root,
        run["injection_config"],
    )
    require(
        injection_path.is_file()
        and run.get("injection_config_sha256")
        == file_sha256(injection_path),
        "Injection config hash changed",
    )

    raw_overrides = run.get("config_overrides", [])
    require(
        isinstance(raw_overrides, list)
        and len(raw_overrides) % 2 == 0,
        "Config overrides are not key/value pairs",
    )
    override_pairs = [
        (str(raw_overrides[index]), str(raw_overrides[index + 1]))
        for index in range(0, len(raw_overrides), 2)
    ]
    require(
        len({key for key, _ in override_pairs}) == len(override_pairs),
        "Config overrides contain duplicate keys",
    )
    overrides = dict(override_pairs)
    for key, expected_value in EXPECTED_CONFIG_OVERRIDES.items():
        require(
            overrides.get(key) == expected_value,
            f"Config override changed for {key}: {overrides.get(key)}",
        )
    effective_config = resolved_path(
        project_root,
        manifest.get("effective_config", ""),
    )
    require(effective_config.is_file(), "Effective config is missing")
    source_provenance = verify_source_provenance(
        provenance=manifest.get("source_provenance", {}),
        manifest=manifest,
        project_root=project_root,
    )
    snapshot_hashes = source_provenance[
        "untracked_sha256_by_path"
    ]
    require(
        snapshot_hashes.get(
            registered_protocol["protocol_relative_path"]
        )
        == registered_protocol["protocol_sha256"],
        "Run source snapshot does not contain the registered protocol",
    )
    baseline_live_path = (
        project_root
        / registered_protocol["baseline_relative_path"]
    )
    require(
        snapshot_hashes.get(
            registered_protocol["baseline_relative_path"]
        )
        == file_sha256(baseline_live_path),
        "Run source snapshot does not contain the corrected baseline",
    )
    return {
        "manifest": manifest,
        "source_state_sha256": source_provenance[
            "source_state_sha256"
        ],
    }


def verify_model_usage(run_dir: Path) -> Dict[str, Any]:
    model_usage_path = (
        run_dir
        / "metrics"
        / "merged_model_usage_stats_val_unseen.json"
    )
    require(
        model_usage_path.is_file(),
        f"Model usage file not found: {model_usage_path}",
    )
    usage = json.loads(model_usage_path.read_text(encoding="utf-8"))
    require(
        usage.get("total_calls") == 0
        and usage.get("total_tokens") == 0,
        f"Expected zero model usage, got {usage}",
    )
    zero_fields = ("calls", "input_tokens", "output_tokens", "total_tokens")
    for model_kind in ("la", "va"):
        selected = usage.get(model_kind, {})
        require(
            all(selected.get(field) == 0 for field in zero_fields),
            f"{model_kind.upper()} usage is non-zero: {selected}",
        )
    require(
        usage.get("num_processes") == 1,
        f"Unexpected process count: {usage.get('num_processes')}",
    )
    process_stats = usage.get("process_stats", [])
    require(len(process_stats) == 1, "Expected one process usage record")
    nested = process_stats[0].get("stats", {})
    require(
        nested.get("total_calls") == 0
        and nested.get("total_tokens") == 0,
        "Per-process total usage is non-zero",
    )
    for model_kind in ("la", "va"):
        selected = nested.get(model_kind, {})
        require(
            all(selected.get(field) == 0 for field in zero_fields),
            f"Per-process {model_kind.upper()} usage is non-zero",
        )
    return usage


def verify_recovery_boundary(
    *,
    run_dir: Path,
    project_root: Path,
    baseline_path: Path,
) -> Dict[str, Any]:
    project_root = project_root.resolve()
    run_dir = resolved_path(project_root, run_dir).resolve()
    baseline_path = resolved_path(project_root, baseline_path).resolve()
    require(baseline_path.is_file(), f"Baseline not found: {baseline_path}")
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    registered_protocol = verify_registered_protocol(
        project_root=project_root,
        baseline_path=baseline_path,
    )
    manifest_report = verify_manifest(
        run_dir=run_dir,
        project_root=project_root,
        baseline=baseline,
        registered_protocol=registered_protocol,
    )

    trace_path = run_dir / "traces" / "episode_trace.jsonl"
    require(trace_path.is_file(), f"Trace not found: {trace_path}")
    records = load_jsonl(trace_path)
    verify_baseline(
        baseline_path,
        project_root,
        trace_path,
    )
    require(
        all(
            str(record.get("episode_id")) == EXPECTED_EPISODE_ID
            for record in records
            if record.get("episode_id") is not None
        ),
        "Candidate trace contains a cross-episode record",
    )

    observed_records = records_for(records, "evidence_envelope_observed")
    belief_records = records_for(records, "belief_snapshot_recorded")
    shadow_records = records_for(records, "shadow_gate_recommendation")
    outcome_records = records_for(records, "outcome_observation_recorded")
    finalized_records = records_for(records, "evidence_envelope_finalized")
    evidence_records = records_for(records, "evidence_item_recorded")
    attempt_records = records_for(records, "recovery_attempt_recorded")

    for name, selected in (
        ("observed Envelopes", observed_records),
        ("BeliefSnapshots", belief_records),
        ("Shadow recommendations", shadow_records),
        ("OutcomeObservations", outcome_records),
        ("finalized Envelopes", finalized_records),
    ):
        require(len(selected) == 26, f"Expected 26 {name}, got {len(selected)}")

    observed_by_proposal = unique_map(
        observed_records,
        description="observed proposals",
        key=lambda record: record["envelope"]["proposal"]["proposal_id"],
    )
    shadow_by_proposal = unique_map(
        shadow_records,
        description="Shadow recommendations",
        key=lambda record: record["proposal_id"],
    )
    outcome_by_proposal = unique_map(
        outcome_records,
        description="proposal-linked outcomes",
        key=lambda record: record["outcome_observation"]["proposal_id"],
    )
    finalized_by_proposal = unique_map(
        finalized_records,
        description="finalized proposals",
        key=lambda record: record["envelope"]["proposal"]["proposal_id"],
    )
    proposal_ids = set(observed_by_proposal)
    require(
        proposal_ids
        == set(shadow_by_proposal)
        == set(outcome_by_proposal)
        == set(finalized_by_proposal),
        "Proposal/Gate/Shadow/outcome/finalized identity sets differ",
    )
    outcome_ids = [
        record["outcome_observation"]["outcome_id"]
        for record in outcome_records
    ]
    require(
        len(set(outcome_ids)) == 26,
        "OutcomeObservation IDs are not unique",
    )

    envelopes = [
        observed_by_proposal[proposal_id]["envelope"]
        for proposal_id in observed_by_proposal
    ]
    proposals = [envelope["proposal"] for envelope in envelopes]
    proposal_by_id = {
        proposal["proposal_id"]: proposal for proposal in proposals
    }
    kind_counts = Counter(
        proposal["decision_kind"] for proposal in proposals
    )
    require(
        dict(kind_counts) == EXPECTED_DECISION_KINDS,
        f"Unexpected DecisionKind counts: {dict(kind_counts)}",
    )
    schema_counts = Counter(
        envelope["schema_version"] for envelope in envelopes
    )
    require(
        dict(schema_counts) == {"1.1.0": 24, "1.2.0": 2},
        f"Unexpected schema distribution: {dict(schema_counts)}",
    )

    gate_counts = Counter(
        record["recommendation"] for record in shadow_records
    )
    require(
        dict(gate_counts) == EXPECTED_GATE_DECISIONS,
        f"Unexpected GateDecision counts: {dict(gate_counts)}",
    )
    recommendation_match_counts = Counter(
        record.get("recommendation_matches_actual")
        for record in shadow_records
    )
    require(
        recommendation_match_counts == {True: 14, False: 12},
        "Unexpected recommendation/actual agreement distribution: "
        f"{dict(recommendation_match_counts)}",
    )
    require(
        all(
            record.get("would_intervene")
            is not record.get("recommendation_matches_actual")
            for record in shadow_records
        ),
        "would_intervene is not the inverse of recommendation agreement",
    )

    belief_by_id = unique_map(
        belief_records,
        description="BeliefSnapshots",
        key=lambda record: record["belief_snapshot"]["belief_id"],
    )
    evidence_by_id = unique_map(
        evidence_records,
        description="EvidenceItems",
        key=lambda record: record["evidence_item"]["evidence_id"],
    )
    for proposal_id, observed_record in observed_by_proposal.items():
        envelope = observed_record["envelope"]
        proposal = envelope["proposal"]
        gate = envelope["gate_result"]
        shadow = shadow_by_proposal[proposal_id]
        finalized_record = finalized_by_proposal[proposal_id]
        finalized = finalized_record["envelope"]
        outcome_record = outcome_by_proposal[proposal_id]
        outcome = outcome_record["outcome_observation"]

        expected_schema = (
            "1.2.0"
            if proposal["decision_kind"]
            in {"recovery_action", "interaction_action"}
            else "1.1.0"
        )
        require(
            envelope["schema_version"] == expected_schema,
            f"{proposal['decision_kind']} used wrong schema",
        )
        require(
            envelope["run_id"] == EXPECTED_RUN_ID
            and envelope["experiment_id"] == EXPECTED_PROTOCOL_ID
            and envelope["episode_id"] == EXPECTED_EPISODE_ID
            and envelope["step"] == proposal["step"],
            f"Envelope identity mismatch for {proposal_id}",
        )
        require(
            envelope["outcome_ref"] is None,
            f"Observed Envelope is not pre-outcome: {proposal_id}",
        )
        require(
            gate["proposal_id"] == proposal_id
            and gate["mode"] == "shadow"
            and gate["recommendation_applied"] is False
            and gate["policy_id"] == "instruction_mismatch_shadow_gate"
            and gate["policy_version"] == "1.1.0",
            f"Gate identity/policy mismatch for {proposal_id}",
        )
        require(
            shadow.get("proposal_id") == proposal_id
            and shadow.get("actual_action") == proposal["action"]
            and shadow.get("decision_kind")
            == proposal["decision_kind"]
            and shadow.get("mode") == gate["mode"]
            and shadow.get("recommendation") == gate["decision"]
            and shadow.get("support_status") == gate["support_status"]
            and shadow.get("reason_codes") == gate["reason_codes"]
            and shadow.get("missing_evidence") == gate["missing_evidence"]
            and shadow.get("conflicting_evidence_ids")
            == gate["conflicting_evidence_ids"]
            and shadow.get("policy_id") == gate["policy_id"]
            and shadow.get("policy_version") == gate["policy_version"]
            and shadow.get("recommendation_applied") is False,
            f"Shadow trace diverges from GateResult for {proposal_id}",
        )
        expected_match = expected_recommendation_matches_actual(
            proposal,
            gate["decision"],
        )
        require(
            shadow.get("recommendation_matches_actual")
            is expected_match
            and shadow.get("would_intervene") is (not expected_match),
            f"Shadow agreement semantics changed for {proposal_id}",
        )
        require(
            not any(
                reason.startswith("shadow_policy_error:")
                for reason in gate["reason_codes"]
            ),
            f"Shadow policy error for {proposal_id}",
        )

        belief_record = belief_by_id.get(proposal["belief_id"])
        require(
            belief_record is not None,
            f"Belief does not resolve for {proposal_id}",
        )
        belief = belief_record["belief_snapshot"]
        require(
            belief["episode_id"] == EXPECTED_EPISODE_ID
            and belief["step"] == proposal["step"]
            and record_index(records, belief_record)
            < record_index(records, observed_record),
            f"Belief timing/identity mismatch for {proposal_id}",
        )
        require(
            proposal["belief_id"] == envelope["belief_ref"]
            and belief["evidence_ids"] == proposal["evidence_ids"]
            and proposal["evidence_ids"] == envelope["evidence_refs"],
            f"Belief/proposal/Envelope evidence mismatch for {proposal_id}",
        )
        for evidence_id in proposal["evidence_ids"]:
            evidence_record = evidence_by_id.get(evidence_id)
            require(
                evidence_record is not None,
                f"Evidence does not resolve: {evidence_id}",
            )
            evidence = evidence_record["evidence_item"]
            require(
                evidence["episode_id"] == EXPECTED_EPISODE_ID
                and evidence["step"] <= proposal["step"]
                and record_index(records, evidence_record)
                < record_index(records, observed_record),
                f"Future/cross-episode evidence used by {proposal_id}",
            )
        require(
            set(gate["conflicting_evidence_ids"]).issubset(
                set(proposal["evidence_ids"])
            ),
            f"Gate conflict ref escaped proposal evidence: {proposal_id}",
        )

        require(
            outcome["proposal_id"] == proposal_id
            and outcome["outcome_id"] == f"outcome:{proposal_id}"
            and outcome["episode_id"] == EXPECTED_EPISODE_ID
            and outcome["start_step"] == proposal["step"]
            and outcome["end_step"] >= outcome["start_step"],
            f"Outcome identity/timing mismatch for {proposal_id}",
        )
        require(
            record_index(records, observed_record)
            < record_index(records, outcome_record)
            < record_index(records, finalized_record),
            f"Outcome/finalized order is invalid for {proposal_id}",
        )
        require(
            finalized["outcome_ref"] == outcome["outcome_id"],
            f"Finalized outcome link is broken for {proposal_id}",
        )
        observed_projection = dict(envelope)
        finalized_projection = dict(finalized)
        observed_projection["outcome_ref"] = outcome["outcome_id"]
        require(
            observed_projection == finalized_projection,
            f"Finalized Envelope rewrote pre-outcome state: {proposal_id}",
        )

    language_decisions = unique_map(
        records_for(records, "language_action_decision"),
        description="language decisions",
        key=lambda record: record["step"],
    )
    vision_decisions = unique_map(
        records_for(records, "vision_action_decision"),
        description="vision decisions",
        key=lambda record: record["step"],
    )
    require(
        len(language_decisions) == 12 and len(vision_decisions) == 12,
        "Expected 12 LA and 12 VA decision records",
    )
    for proposal in proposals:
        kind = proposal["decision_kind"]
        if kind not in {"language_action", "vision_action"}:
            continue
        decision_record = (
            language_decisions[str(proposal["step"])]
            if kind == "language_action"
            else vision_decisions[str(proposal["step"])]
        )
        decision = (
            decision_record["decision"]
            if kind == "language_action"
            else decision_record["bbox"]
        )
        require(
            proposal["action"] == decision.get("action", "NAVIGATE"),
            f"Proposal/actual action mismatch at {kind}:{proposal['step']}",
        )
        expected_parameter_keys = (
            ("direction", "waypoint")
            if kind == "language_action"
            else ("target", "x", "y", "width", "height", "bbox_format")
        )
        expected_parameters = {
            key: decision[key]
            for key in expected_parameter_keys
            if key in decision
        }
        require(
            proposal["parameters"] == expected_parameters,
            f"Proposal/actual parameters mismatch at {kind}:{proposal['step']}",
        )
        require(
            proposal["producer"] == "decision_replay",
            f"LA/VA proposal did not come from replay at step {proposal['step']}",
        )
        observed_record = observed_by_proposal[proposal["proposal_id"]]
        require(
            record_index(records, observed_record)
            < record_index(records, decision_record),
            f"LA/VA Envelope was emitted after action at step {proposal['step']}",
        )

    for kind, expected_steps in EXPECTED_ALLOW_STEPS.items():
        actual_steps = {
            int(proposal_by_id[record["proposal_id"]]["step"])
            for record in shadow_records
            if record["decision_kind"] == kind
            and record["recommendation"] == "allow"
        }
        require(
            actual_steps == expected_steps,
            f"{kind} allow steps changed: {sorted(actual_steps)}",
        )
    for kind, expected_steps in EXPECTED_GATHER_STEPS.items():
        actual_steps = {
            int(proposal_by_id[record["proposal_id"]]["step"])
            for record in shadow_records
            if record["decision_kind"] == kind
            and record["recommendation"] == "gather_evidence"
        }
        require(
            actual_steps == expected_steps,
            f"{kind} gather steps changed: {sorted(actual_steps)}",
        )

    recovery_envelope = unique_record(
        envelopes,
        description="recovery Envelope",
        predicate=lambda envelope: (
            envelope["proposal"]["decision_kind"] == "recovery_action"
        ),
    )
    interaction_envelope = unique_record(
        envelopes,
        description="interaction Envelope",
        predicate=lambda envelope: (
            envelope["proposal"]["decision_kind"] == "interaction_action"
        ),
    )
    recovery = recovery_envelope["proposal"]
    interaction = interaction_envelope["proposal"]
    require(
        recovery["step"] == 157
        and recovery["action"] == "ACTIVATE_INSTRUCTION_MISMATCH_RECOVERY"
        and recovery["producer"] == "existing_lavira_recovery"
        and recovery["expected_outcome"]
        == {"status": "recovery_context_activated"},
        "Recovery proposal contract changed",
    )
    require(
        interaction["step"] == 157
        and interaction["action"] == "REQUEST_HUMAN_CLARIFICATION"
        and interaction["producer"] == "existing_lavira_interaction"
        and interaction["expected_outcome"]
        == {"status": "human_clarification_received"},
        "Interaction proposal contract changed",
    )
    require(
        set(recovery["parameters"])
        == {
            "landmark",
            "source",
            "location_id",
            "negative_evidence_count",
            "aggregate_evidence_id",
        },
        "Recovery conditional required fields changed",
    )
    require(
        set(interaction["parameters"])
        == {
            "question_index",
            "question",
            "landmark",
            "aggregate_evidence_id",
            *QUERY_FLAGS,
            "information_source",
            "distinguishes_hypotheses",
            "question_budget_remaining",
        },
        "Interaction conditional required fields changed",
    )
    require(
        recovery_envelope["gate_result"]["decision"] == "suspicious"
        and interaction_envelope["gate_result"]["decision"] == "ask",
        "Typed recovery/interaction GateDecision changed",
    )

    aggregate_id = recovery["parameters"]["aggregate_evidence_id"]
    landmark = recovery["parameters"]["landmark"]
    require(
        aggregate_id == interaction["parameters"]["aggregate_evidence_id"]
        and landmark == interaction["parameters"]["landmark"],
        "Recovery and interaction use different aggregate context",
    )
    require(
        aggregate_id in recovery["evidence_ids"]
        and aggregate_id in interaction["evidence_ids"],
        "Typed proposal omits its aggregate evidence",
    )
    require(
        recovery_envelope["gate_result"]["conflicting_evidence_ids"]
        == [aggregate_id]
        and interaction_envelope["gate_result"][
            "conflicting_evidence_ids"
        ]
        == [aggregate_id],
        "Typed GateResult does not point exactly to the aggregate",
    )

    aggregate_record = evidence_by_id.get(aggregate_id)
    require(aggregate_record is not None, "Aggregate reference does not resolve")
    aggregate = aggregate_record["evidence_item"]
    require(
        aggregate["episode_id"] == EXPECTED_EPISODE_ID
        and aggregate["step"] == 157
        and aggregate["node_id"]
        == "node:312:landmark_conflict_quorum"
        and aggregate["source_modality"] == "vision"
        and aggregate["evidence_level"] == "aggregated"
        and aggregate["producer"] == "landmark_conflict_quorum_aggregator"
        and aggregate["claim"]
        == {
            "subject": landmark,
            "predicate": "not_visible_across_diverse_observations",
            "object": "episode:312",
        }
        and aggregate["relation"] == "conflicts"
        and aggregate["status"] == "confirmed",
        "Referenced aggregate is not canonical",
    )
    atomic_ids = aggregate["provenance"].get("atomic_evidence_ids", [])
    require(
        len(atomic_ids) == 9 and len(set(atomic_ids)) == 9,
        f"Expected 9 unique atomic aggregate inputs, got {len(atomic_ids)}",
    )
    require(
        aggregate["provenance"].get("trigger_evidence_id")
        == atomic_ids[-1]
        and aggregate["provenance"].get("thresholds")
        == EXPECTED_AGGREGATE_THRESHOLDS,
        "Aggregate trigger/threshold provenance changed",
    )
    atomic_records = []
    sources = set()
    locations = set()
    atomic_steps = []
    for atomic_id in atomic_ids:
        atomic_record = evidence_by_id.get(atomic_id)
        require(
            atomic_record is not None,
            f"Aggregate atomic ref does not resolve: {atomic_id}",
        )
        atomic = atomic_record["evidence_item"]
        require(
            atomic["episode_id"] == EXPECTED_EPISODE_ID
            and atomic["evidence_level"] == "atomic"
            and atomic["producer"] == "legacy_landmark_observation_adapter"
            and atomic["claim"]["subject"] == landmark
            and atomic["claim"]["predicate"] == "visible_at"
            and atomic["relation"] == "conflicts"
            and atomic["status"] == "provisional"
            and atomic["observation"] == {"visibility": "not_observed"},
            f"Invalid atomic conflict input: {atomic_id}",
        )
        require(
            record_index(records, atomic_record)
            < record_index(records, aggregate_record),
            f"Aggregate references a future atomic item: {atomic_id}",
        )
        sources.add(atomic["provenance"]["source"])
        locations.add(atomic["provenance"]["location_id"])
        atomic_steps.append(atomic["step"])
        atomic_records.append(atomic_record)
    require(
        atomic_steps == [78, 81, 82, 86, 116, 119, 128, 129, 157],
        f"Aggregate atomic step sequence changed: {atomic_steps}",
    )
    require(
        sources == {"vision_frame", "language_panorama"}
        and locations == {"0", "1"}
        and aggregate["observation"]
        == {
            "observation_count": 9,
            "source_count": 2,
            "location_count": 2,
            "sources": ["language_panorama", "vision_frame"],
            "locations": ["0", "1"],
        },
        "Aggregate diversity summary does not match atomic inputs",
    )

    quorum_record = unique_record(
        records,
        description="landmark conflict quorum record",
        predicate=lambda record: (
            record.get("event") == "landmark_conflict_quorum_recorded"
            and record.get("evidence_id") == aggregate_id
        ),
    )
    require(
        quorum_record["step"] == 157
        and quorum_record["atomic_evidence_ids"] == atomic_ids
        and quorum_record["observation"] == aggregate["observation"],
        "Quorum trace diverges from aggregate EvidenceItem",
    )
    opened_hypothesis_record = unique_record(
        records,
        description="opened instruction-mismatch hypothesis",
        predicate=lambda record: (
            record.get("event") == "hypothesis_transition_recorded"
            and record.get("transition", {}).get("transition_type") == "opened"
            and record.get("transition", {}).get("evidence_ids")
            == [aggregate_id]
        ),
    )
    opened_hypothesis = opened_hypothesis_record["hypothesis"]
    hypothesis_id = opened_hypothesis["hypothesis_id"]
    require(
        opened_hypothesis_record["step"] == 157
        and opened_hypothesis["episode_id"] == EXPECTED_EPISODE_ID
        and opened_hypothesis["hypothesis_type"] == "instruction_mismatch"
        and opened_hypothesis["assessment"] == "supported"
        and opened_hypothesis["lifecycle"] == "active"
        and opened_hypothesis["supporting_evidence_ids"] == [aggregate_id]
        and opened_hypothesis["conflicting_evidence_ids"] == []
        and opened_hypothesis_record["transition"]["hypothesis_id"]
        == hypothesis_id
        and opened_hypothesis_record["transition"]["to_assessment"]
        == "supported"
        and opened_hypothesis_record["transition"]["to_lifecycle"]
        == "active",
        "Opened hypothesis does not represent the aggregate conflict",
    )
    for proposal in (recovery, interaction):
        belief = belief_by_id[proposal["belief_id"]]["belief_snapshot"]
        require(
            proposal["uncertainty_state_id"] == hypothesis_id
            and belief["active_hypotheses"] == [hypothesis_id],
            f"Typed proposal lacks active mismatch context: {proposal['proposal_id']}",
        )

    query_parameters = interaction["parameters"]
    require(
        all(query_parameters.get(flag) is True for flag in QUERY_FLAGS),
        "Interaction QueryGate flags are not all true",
    )
    require(
        query_parameters["question_index"] == 1
        and isinstance(query_parameters["question"], str)
        and bool(query_parameters["question"].strip())
        and isinstance(query_parameters["information_source"], str)
        and bool(query_parameters["information_source"].strip())
        and isinstance(
            query_parameters["distinguishes_hypotheses"],
            list,
        )
        and bool(query_parameters["distinguishes_hypotheses"])
        and all(
            isinstance(item, str) and bool(item.strip())
            for item in query_parameters["distinguishes_hypotheses"]
        )
        and query_parameters["question_budget_remaining"] == 4,
        "Interaction typed QueryGate context is invalid",
    )

    human_records = [
        record
        for record in evidence_records
        if record["evidence_item"]["source_modality"] == "human_feedback"
    ]
    require(
        len(human_records) == 1,
        f"Expected one human EvidenceItem, got {len(human_records)}",
    )
    human_record = human_records[0]
    human = human_record["evidence_item"]
    human_id = human["evidence_id"]
    require(
        human["episode_id"] == EXPECTED_EPISODE_ID
        and human["step"] == 157
        and human["producer"] == "legacy_dialogue_turn_adapter"
        and human["evidence_level"] == "atomic"
        and human["status"] == "provisional"
        and human["provenance"]["question_index"] == 1
        and human["observation"]["question"]
        == query_parameters["question"],
        "Human EvidenceItem does not match the interaction proposal",
    )
    require(
        human_id not in recovery["evidence_ids"]
        and human_id not in interaction["evidence_ids"],
        "A pre-answer proposal references future human evidence",
    )
    step_160_vision = unique_record(
        proposals,
        description="step-160 vision proposal",
        predicate=lambda proposal: (
            proposal["decision_kind"] == "vision_action"
            and proposal["step"] == 160
        ),
    )
    require(
        human_id in step_160_vision["evidence_ids"],
        "Step-160 VA does not reference the prior human evidence",
    )

    recovery_decision_record = unique_record(
        records,
        description="recovery action decision",
        predicate=lambda record: (
            record.get("event") == "recovery_action_decision"
            and record.get("proposal_id") == recovery["proposal_id"]
        ),
    )
    interaction_decision_record = unique_record(
        records,
        description="interaction action decision",
        predicate=lambda record: (
            record.get("event") == "interaction_action_decision"
            and record.get("proposal_id") == interaction["proposal_id"]
        ),
    )
    require(
        recovery_decision_record["step"] == 157
        and recovery_decision_record["decision"]
        == {"action": recovery["action"], **recovery["parameters"]},
        "Recovery decision trace diverges from its proposal",
    )
    require(
        interaction_decision_record["step"] == 157
        and interaction_decision_record["decision"]
        == {"action": interaction["action"], **interaction["parameters"]},
        "Interaction decision trace diverges from its proposal",
    )

    request_record = unique_record(
        records,
        description="mismatch clarification request",
        predicate=lambda record: (
            record.get("event") == "dialogue_help_requested"
            and record.get("trigger") == "mismatch_quorum"
        ),
    )
    answer_record = unique_record(
        records,
        description="mismatch clarification answer",
        predicate=lambda record: (
            record.get("event") == "dialogue_help_answered"
            and record.get("trigger") == "mismatch_quorum"
        ),
    )
    require(
        request_record["step"] == 157
        and request_record["proposal_id"] == interaction["proposal_id"]
        and request_record["question_index"]
        == query_parameters["question_index"]
        and request_record["question"] == query_parameters["question"],
        "Clarification request diverges from interaction proposal",
    )
    require(
        answer_record["step"] == 157
        and answer_record["proposal_id"] == interaction["proposal_id"]
        and answer_record["question_index"]
        == query_parameters["question_index"]
        and answer_record["answer"] == human["observation"]["answer"],
        "Clarification answer diverges from human evidence",
    )

    answer_hypothesis_record = unique_record(
        records,
        description="human-answer hypothesis update",
        predicate=lambda record: (
            record.get("event") == "hypothesis_transition_recorded"
            and record.get("transition", {}).get("transition_type")
            == "assessment_updated"
            and record.get("transition", {}).get("evidence_ids")
            == [human_id]
        ),
    )
    require(
        answer_hypothesis_record["step"] == 157
        and answer_hypothesis_record["hypothesis"]["hypothesis_id"]
        == hypothesis_id
        and answer_hypothesis_record["hypothesis"]["lifecycle"] == "active"
        and answer_hypothesis_record["hypothesis"]["assessment"]
        == "supported"
        and answer_hypothesis_record["hypothesis"][
            "supporting_evidence_ids"
        ]
        == [aggregate_id, human_id],
        "Human answer did not update the active mismatch hypothesis",
    )

    require(
        len(attempt_records) == 1,
        f"Expected one RecoveryAttempt, got {len(attempt_records)}",
    )
    attempt_record = attempt_records[0]
    attempt = attempt_record["recovery_attempt"]
    require(
        attempt_record["step"] == 157
        and attempt["episode_id"] == EXPECTED_EPISODE_ID
        and attempt["step"] == 157
        and attempt["action"] == "request_human_clarification"
        and attempt["status"] == "completed"
        and attempt["proposal_id"] == interaction["proposal_id"]
        and attempt["schema_name"] == "mis_vln.recovery_attempt"
        and attempt["schema_version"] == "1.2.0"
        and attempt["produced_evidence_ids"] == [human_id]
        and attempt["hypothesis_ids"] == [hypothesis_id],
        "RecoveryAttempt reference graph is invalid",
    )

    recovery_outcome_record = outcome_by_proposal[recovery["proposal_id"]]
    interaction_outcome_record = outcome_by_proposal[
        interaction["proposal_id"]
    ]
    recovery_outcome = recovery_outcome_record["outcome_observation"]
    interaction_outcome = interaction_outcome_record[
        "outcome_observation"
    ]
    require(
        recovery_outcome["outcome_status"] == "matched"
        and recovery_outcome["observations"]
        == {
            "boundary": "recovery_activation",
            "activated": True,
        }
        and recovery_outcome["evidence_ids"] == [],
        "Recovery outcome does not mean successful context activation",
    )
    require(
        interaction_outcome["outcome_status"] == "matched"
        and interaction_outcome["observations"]
        == {
            "boundary": "human_clarification_answer",
            "question_index": 1,
            "answer_received": True,
        }
        and interaction_outcome["evidence_ids"] == [human_id],
        "Interaction outcome does not mean a recorded human answer",
    )
    outcome_status_counts = Counter(
        record["outcome_observation"]["outcome_status"]
        for record in outcome_records
    )
    require(
        outcome_status_counts == {"inconclusive": 23, "matched": 3},
        f"Unexpected outcome distribution: {dict(outcome_status_counts)}",
    )
    stop_proposal = unique_record(
        proposals,
        description="terminal STOP proposal",
        predicate=lambda proposal: (
            proposal["decision_kind"] == "vision_action"
            and proposal["action"] == "STOP"
        ),
    )
    stop_outcome = outcome_by_proposal[
        stop_proposal["proposal_id"]
    ]["outcome_observation"]
    require(
        stop_proposal["step"] == 212
        and stop_outcome["outcome_status"] == "matched"
        and stop_outcome["observations"]
        == {
            "boundary": "episode_end",
            "metrics": baseline["terminal_metrics"],
        },
        "Terminal STOP is not the third matched outcome",
    )
    for proposal in proposals:
        if (
            proposal["decision_kind"]
            not in {"language_action", "vision_action"}
            or proposal["proposal_id"] == stop_proposal["proposal_id"]
        ):
            continue
        require(
            outcome_by_proposal[proposal["proposal_id"]][
                "outcome_observation"
            ]["outcome_status"]
            == "inconclusive",
            f"Nonterminal LA/VA outcome is not inconclusive: "
            f"{proposal['proposal_id']}",
        )

    step_157_language_record = unique_record(
        observed_records,
        description="step-157 LA Envelope",
        predicate=lambda record: (
            record["envelope"]["proposal"]["decision_kind"]
            == "language_action"
            and record["envelope"]["proposal"]["step"] == 157
        ),
    )
    require(
        aggregate_id
        not in step_157_language_record["envelope"]["proposal"][
            "evidence_ids"
        ],
        "Step-157 LA references its later aggregate",
    )
    language_decision_record = language_decisions["157"]
    activation_record = unique_record(
        records,
        description="recovery activation",
        predicate=lambda record: (
            record.get("event") == "landmark_mismatch_recovery_activated"
            and record.get("proposal_id") == recovery["proposal_id"]
        ),
    )
    autonomous_record = unique_record(
        records,
        description="autonomous recovery assessment",
        predicate=lambda record: (
            record.get("event") == "autonomous_recovery_assessed"
            and record.get("step") == 157
        ),
    )
    query_record = unique_record(
        records,
        description="interaction QueryGate selection",
        predicate=lambda record: (
            record.get("event") == "interaction_query_selected"
            and record.get("step") == 157
        ),
    )
    require(
        query_record.get("approved") is True
        and all(
            query_record.get(flag) == query_parameters[flag]
            for flag in QUERY_FLAGS
        )
        and query_record.get("information_source")
        == query_parameters["information_source"]
        and query_record.get("distinguishes_hypotheses")
        == query_parameters["distinguishes_hypotheses"],
        "QueryGate trace diverges from interaction proposal",
    )
    recovery_observed_record = observed_by_proposal[
        recovery["proposal_id"]
    ]
    interaction_observed_record = observed_by_proposal[
        interaction["proposal_id"]
    ]
    recovery_shadow_record = shadow_by_proposal[recovery["proposal_id"]]
    interaction_shadow_record = shadow_by_proposal[
        interaction["proposal_id"]
    ]
    recovery_finalized_record = finalized_by_proposal[
        recovery["proposal_id"]
    ]
    interaction_finalized_record = finalized_by_proposal[
        interaction["proposal_id"]
    ]
    facts_record = unique_record(
        records,
        description="dialogue facts update",
        predicate=lambda record: (
            record.get("event") == "dialogue_facts_updated"
            and record.get("proposal_id") == interaction["proposal_id"]
        ),
    )
    causal_records = (
        step_157_language_record,
        language_decision_record,
        atomic_records[-1],
        aggregate_record,
        quorum_record,
        opened_hypothesis_record,
        belief_by_id[recovery["belief_id"]],
        recovery_observed_record,
        recovery_shadow_record,
        recovery_decision_record,
        activation_record,
        recovery_outcome_record,
        recovery_finalized_record,
        autonomous_record,
        query_record,
        belief_by_id[interaction["belief_id"]],
        interaction_observed_record,
        interaction_shadow_record,
        interaction_decision_record,
        request_record,
        answer_record,
        human_record,
        answer_hypothesis_record,
        attempt_record,
        facts_record,
        interaction_outcome_record,
        interaction_finalized_record,
    )
    causal_indices = [
        record_index(records, record) for record in causal_records
    ]
    require(
        causal_indices == sorted(causal_indices)
        and len(set(causal_indices)) == len(causal_indices),
        f"Recovery causal order is invalid: {causal_indices}",
    )

    usage = verify_model_usage(run_dir)
    return {
        "run_id": run_dir.name,
        "protocol_id": EXPECTED_PROTOCOL_ID,
        "trial_index": EXPECTED_TRIAL_INDEX,
        "source_state_sha256": manifest_report[
            "source_state_sha256"
        ],
        "trace_records": len(records),
        "proposal_counts": dict(kind_counts),
        "schema_counts": dict(schema_counts),
        "gate_counts": dict(gate_counts),
        "recommendation_matches_actual": {
            str(key).lower(): value
            for key, value in recommendation_match_counts.items()
        },
        "recommendation_applied": 0,
        "outcome_status_counts": dict(outcome_status_counts),
        "typed_outcomes": {
            "recovery": recovery_outcome["outcome_status"],
            "interaction": interaction_outcome["outcome_status"],
        },
        "behavioral_baseline": "verified",
        "model_calls": usage["total_calls"],
        "model_tokens": usage["total_tokens"],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--run-dir",
        type=Path,
        required=True,
    )
    parser.add_argument(
        "--project-root",
        type=Path,
        default=Path("."),
    )
    parser.add_argument(
        "--baseline",
        type=Path,
        default=Path(
            "docs/reconstruction/exp008_behavioral_baseline_v2.json"
        ),
    )
    args = parser.parse_args()
    report = verify_recovery_boundary(
        run_dir=args.run_dir,
        project_root=args.project_root,
        baseline_path=args.baseline,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
