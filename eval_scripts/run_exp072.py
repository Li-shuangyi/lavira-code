#!/usr/bin/env python3
"""Run the frozen three-sequence EXP-072 Level-1 architecture test."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp037 import execute, has_episode_end, resolved_condition_overrides
from eval_scripts.run_exp070 import level1_gates
from eval_scripts.treatment_contract import validate_resolved_config, write_run_evaluation


PROTOCOL_PATH = Path(os.environ.get(
    "MIS_VLN_PROTOCOL_PATH",
    ROOT / "experiment_protocols/exp072_unified_recovery_level1.json",
))


def load_protocol() -> dict:
    return json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))


def source_fingerprint(protocol: dict) -> str:
    digest = hashlib.sha256()
    for relative in protocol["code_snapshot"]["files"]:
        digest.update(relative.encode())
        digest.update((ROOT / relative).read_bytes())
    return digest.hexdigest()


def artifact_path(artifacts: Path, registered_path: str) -> Path:
    path = Path(registered_path)
    if path.parts and path.parts[0] == "artifacts":
        return artifacts.joinpath(*path.parts[1:])
    return ROOT / path


def plan(protocol: dict) -> list[dict]:
    return [
        {
            "trial_index": index,
            "condition": "mechanism",
            "role": "level1_feasibility",
            **unit,
        }
        for index, unit in enumerate(
            protocol["selection_contract"]["selected_units"], 1
        )
    ]


def architecture_gates(
    events: list[dict],
    treatment: dict,
    *,
    accumulated_evidence: bool = False,
    stop_v2: bool = False,
) -> dict[str, bool]:
    gates = level1_gates(events, treatment)
    patch_index = next(
        (
            index
            for index, event in enumerate(events)
            if event.get("event") == "confirmed_instruction_patch_applied"
        ),
        None,
    )
    patch = events[patch_index] if patch_index is not None else {}
    post_patch_events = events[patch_index + 1 :] if patch_index is not None else []
    if accumulated_evidence:
        lifecycle_names = (
            "landmark_mismatch_opportunity",
            "landmark_mismatch_recovery_activated",
            "dialogue_help_requested",
            "confirmed_instruction_patch_applied",
            "dialogue_facts_updated",
            "stale_route_state_invalidated",
        )
        lifecycle_indexes = [
            next(
                (
                    index
                    for index, event in enumerate(events)
                    if event.get("event") == name
                ),
                None,
            )
            for name in lifecycle_names
        ]
        gates.pop("immediate_lifecycle", None)
        gates["ordered_accumulated_lifecycle"] = (
            all(index is not None for index in lifecycle_indexes)
            and lifecycle_indexes == sorted(lifecycle_indexes)
        )
        gates["canonical_state_committed"] = any(
            event.get("event") == "canonical_task_state_committed"
            and event.get("objective_id") == patch.get("objective_id")
            and event.get("route_version") == patch.get("route_version")
            for event in post_patch_events
        )
    outcomes = [
        event
        for event in post_patch_events
        if event.get("event") == "canonical_action_outcome_recorded"
    ]

    def transaction_is_bound(event: dict) -> bool:
        command = event.get("command") or {}
        outcome = event.get("outcome") or {}
        return all(
            (
                command.get("command_id"),
                command.get("command_id") == outcome.get("command_id"),
                command.get("objective_id") == outcome.get("objective_id"),
                command.get("route_version") == outcome.get("route_version"),
                command.get("expected_outcome") == outcome.get("expected_outcome"),
            )
        )

    def terminal_is_bound(event: dict) -> bool:
        command = event.get("command") or {}
        outcome = event.get("outcome") or {}
        if command.get("expected_outcome") != "episode_terminal":
            return True
        return all(
            (
                command.get("terminal_proposal_id"),
                command.get("terminal_snapshot_digest"),
                command.get("terminal_proposal_id")
                == outcome.get("terminal_proposal_id"),
                command.get("terminal_snapshot_digest")
                == outcome.get("terminal_snapshot_digest"),
            )
        )

    gates.update(
        {
            "canonical_action_transaction_closed": bool(outcomes)
            and all(transaction_is_bound(event) for event in outcomes),
            "post_replacement_objective_bound": bool(outcomes)
            and all(
                (event.get("command") or {}).get("objective_id")
                == patch.get("objective_id")
                for event in outcomes
            ),
            "terminal_snapshot_bound": all(
                terminal_is_bound(event) for event in outcomes
            ),
        }
    )
    if stop_v2:
        stop_dispositions = [
            event
            for event in events
            if event.get("event") == "enforced_gate_disposition"
            and event.get("candidate_action") == "STOP"
        ]
        terminal_commands = [
            event
            for event in events
            if event.get("event") == "canonical_action_outcome_recorded"
            and (event.get("command") or {}).get("expected_outcome")
            == "episode_terminal"
        ]
        terminal_dispositions = [
            event.get("final_disposition")
            for event in events
            if event.get("final_disposition")
        ]
        final_disposition = bool(terminal_dispositions) and (
            terminal_dispositions[-1]
            in {
                "evidence_supported",
                "best_effort_residual_uncertainty",
                "terminal_verification_contradicted",
                "terminal_verification_safe_failure",
            }
        )
        gates.update(
            {
                "stop_v2_bounded_attempts": 1 <= len(stop_dispositions) <= 3,
                "stop_v2_terminal_disposition": final_disposition,
                "stop_v2_exactly_one_terminal_command": (
                    len(terminal_commands) == 1
                ),
                "stop_v2_correction_audited": (
                    len(stop_dispositions) == 1
                    or any(
                        event.get("event")
                        in {
                            "terminal_directed_correction_requested",
                            "terminal_geometry_target_selected",
                        }
                        for event in events
                    )
                ),
            }
        )
    return gates


def conditional_vision_delivery_gates(
    events: list[dict], gates: dict[str, bool], *, require_legacy_vision: bool = True
) -> tuple[dict[str, bool], dict]:
    """Require recovery delivery only after quorum; always gate vision quality."""
    quality_events = [
        event
        for event in events
        if event.get("event") == "vision_landmark_observation_quality"
    ]
    quorum_reached = any(
        event.get("event") == "landmark_observation"
        and event.get("negative_quorum_met") is True
        for event in events
    )
    diagnostic = dict(gates)
    result = dict(gates)
    if not quorum_reached:
        for name in (
            "required_lifecycle_complete",
            "answer_confirmed",
            "objective_replaced",
            "route_invalidated",
            "canonical_state_committed",
            "ordered_accumulated_lifecycle",
            "canonical_action_transaction_closed",
            "post_replacement_objective_bound",
            "stop_v2_bounded_attempts",
            "stop_v2_terminal_disposition",
            "stop_v2_exactly_one_terminal_command",
            "stop_v2_correction_audited",
        ):
            result[name] = True
    result["vision_quality_classified"] = not require_legacy_vision or (
        bool(quality_events) and all(
        event.get("visibility") in {"observed", "not_observed", "unknown"}
        and (
            event.get("visibility") != "unknown"
            or event.get("unknown_reason")
            in {"parse_failure", "not_testable", "ambiguous"}
        )
        for event in quality_events)
    )
    result["vision_source_determinate"] = not require_legacy_vision or any(
        event.get("determinate") is True for event in quality_events
    )
    return result, {
        "lifecycle_required": quorum_reached,
        "raw_lifecycle_gates": diagnostic,
        "vision_quality_events": len(quality_events),
        "vision_determinate_events": sum(
            event.get("determinate") is True for event in quality_events
        ),
        "vision_unknown_reasons": [
            event.get("unknown_reason")
            for event in quality_events
            if event.get("determinate") is not True
        ],
        "visual_source_unavailable_events": sum(
            event.get("event") == "visual_source_unavailable"
            for event in events
        ),
    }


def atomic_visual_gates(
    events: list[dict], gates: dict[str, bool], diagnostics: dict | None,
    protocol: dict | None = None,
) -> tuple[dict[str, bool], dict]:
    """Gate the independent, panorama-first, one-position visual workflow."""
    atomic = [
        event for event in events
        if event.get("event") == "atomic_landmark_observation"
    ]
    requests = [
        event for event in events
        if event.get("event") == "visual_reobservation_requested"
    ]
    local_requests = [
        event for event in requests
        if (event.get("request") or {}).get("kind") == "local_next_best_view"
    ]
    coupled_authoritative = [
        event for event in events
        if event.get("event") == "landmark_observation"
        and event.get("source") in {"language_panorama", "vision_frame"}
        and event.get("relevant") is True
    ]
    coupled_hints_ignored = [
        event for event in events
        if event.get("event") == "coupled_visual_hint_ignored"
    ]
    exhausted_indices = [
        index for index, event in enumerate(events)
        if event.get("event") == "visual_reobservation_requested"
        and (event.get("request") or {}).get("kind") == "exhausted"
    ]
    search_decisions = {"language_action_decision", "vision_action_decision"}
    belief_gate = bool((protocol or {}).get("belief_ask_gate"))
    exhaustion_closed = True
    for index in exhausted_indices:
        later_events = events[index + 1:]
        closure_index = next(
            (
                offset
                for offset, later in enumerate(later_events)
                if later.get("event")
                in {
                    "bounded_visual_search_terminated",
                    "landmark_mismatch_recovery_activated",
                }
            ),
            None,
        )
        if closure_index is None or any(
            later.get("event") in search_decisions
            for later in later_events[:closure_index]
        ):
            exhaustion_closed = False
            break
        if not belief_gate and any(
            later.get("event") in search_decisions
            for later in later_events[closure_index + 1:]
        ):
            exhaustion_closed = False
            break
    positions_by_objective: dict[str, set[tuple]] = {}
    routes_by_objective: dict[str, set] = {}
    for event in atomic:
        objective = str(event.get("objective_id"))
        positions_by_objective.setdefault(objective, set()).add(
            tuple(event.get("position_bucket") or ())
        )
        routes_by_objective.setdefault(objective, set()).add(
            event.get("route_version")
        )
    result = dict(gates)
    result.update({
        "atomic_visual_classified": bool(atomic) and all(
            event.get("visibility") in {"observed", "not_observed", "unknown"}
            and (
                event.get("visibility") != "unknown"
                or event.get("unknown_reason")
                in {"parse_failure", "not_testable", "ambiguous"}
            )
            for event in atomic
        ),
        "atomic_visual_determinate": any(
            event.get("visibility") in {"observed", "not_observed"}
            for event in atomic
        ),
        "atomic_visual_no_authority": all(
            not any(
                field in event
                for field in ("action", "target", "todos", "ask", "stop")
            )
            for event in atomic
        ),
        "atomic_visual_frontier_ready": bool(atomic) and all(
            event.get("frontier_ready") is True for event in atomic
        ),
        "atomic_visual_at_most_two_positions": all(
            len(positions) <= 2 for positions in positions_by_objective.values()
        ),
        "atomic_visual_at_most_one_local_request": len(local_requests) <= 1,
        "atomic_visual_exhaustion_closes_search": exhaustion_closed,
        "atomic_visual_route_preserved": all(
            len(routes) == 1 for routes in routes_by_objective.values()
        ),
        "atomic_visual_coupled_authority_removed": (
            not coupled_authoritative and bool(coupled_hints_ignored)
        ),
    })
    protocol = protocol or {}
    if protocol.get("atomic_visual_require_local_request") is True:
        result["atomic_visual_exactly_one_local_request"] = (
            len(local_requests) == 1
        )
    expected_positions = protocol.get("atomic_visual_expected_positions")
    if expected_positions is not None:
        result["atomic_visual_expected_positions"] = (
            bool(positions_by_objective)
            and all(
                len(positions) == int(expected_positions)
                for positions in positions_by_objective.values()
            )
        )
    merged = dict(diagnostics or {})
    merged.update({
        "atomic_visual_events": len(atomic),
        "atomic_visual_determinate_events": sum(
            event.get("visibility") in {"observed", "not_observed"}
            for event in atomic
        ),
        "atomic_visual_position_counts": {
            objective: len(positions)
            for objective, positions in positions_by_objective.items()
        },
        "atomic_visual_local_requests": len(local_requests),
        "atomic_visual_exhaustions": len(exhausted_indices),
        "atomic_visual_exhaustion_terminations": sum(
            event.get("event") == "bounded_visual_search_terminated"
            for event in events
        ),
        "atomic_visual_coupled_authoritative_events": len(
            coupled_authoritative
        ),
        "atomic_visual_coupled_hints_ignored": len(coupled_hints_ignored),
    })
    return result, merged


def belief_ask_gates(
    events: list[dict], gates: dict[str, bool], expected_ask: bool | None,
    raw_lifecycle_gates: dict[str, bool] | None = None,
) -> tuple[dict[str, bool], dict]:
    """Verify Evidence→Belief→Gate authority on one frozen unit."""
    snapshots = [
        event for event in events
        if event.get("event") == "landmark_belief_snapshot_committed"
    ]
    ready = [event for event in snapshots if event.get("ask_ready") is True]
    aggregates = [
        event.get("evidence_item") or {}
        for event in events
        if event.get("event") == "evidence_item_recorded"
        and (event.get("evidence_item") or {}).get("producer")
        == "landmark_belief_assessor"
    ]
    questions = [
        event for event in events
        if event.get("event") == "dialogue_help_requested"
    ]
    belief_questions = [
        event for event in questions if event.get("trigger") == "belief_gate"
    ]
    required_beliefs = {
        "route_landmark_expected",
        "observation_frontier_grounded",
        "bounded_visual_verification_complete",
        "expected_landmark_mismatch",
        "action_relevant_ambiguity",
        "autonomous_discriminator_available",
    }
    snapshot_beliefs = [
        item
        for event in snapshots
        for item in ((event.get("belief_set") or {}).get("beliefs") or ())
    ]
    conditional_expectation = expected_ask is None
    should_ask = bool(ready) if conditional_expectation else bool(expected_ask)

    def assessment_has_provenance(item: dict) -> bool:
        assessment = item.get("assessment")
        if assessment == "supported":
            return bool(item.get("supporting_evidence_ids"))
        if assessment == "contradicted":
            return bool(item.get("conflicting_evidence_ids"))
        return assessment == "inconclusive"

    result = dict(gates)
    result.update({
        "belief_snapshot_recorded": (
            bool(snapshots) or conditional_expectation
        ),
        "belief_current_binding": all(
            bool((event.get("belief_set") or {}).get("objective_id"))
            and isinstance(
                (event.get("belief_set") or {}).get("route_version"), int
            )
            and isinstance(
                (event.get("belief_set") or {}).get("spatial_revision"), int
            )
            for event in snapshots
        ),
        "belief_ask_matches_registered_unit": (
            bool(ready) and len(belief_questions) == 1
            if should_ask
            else not ready and not questions
        ),
        "belief_aggregate_exactly_once": (
            len(aggregates) == 1 if should_ask else len(aggregates) == 0
        ),
        "belief_no_duplicate_ask": len(questions) <= 1,
        "belief_source_count_not_authority": all(
            "source_count" not in (item.get("observation") or {})
            for item in aggregates
        ),
        "belief_registered_set_exact": all(
            {
                item.get("belief_type")
                for item in ((event.get("belief_set") or {}).get("beliefs") or ())
            } == required_beliefs
            for event in snapshots
        ),
        "belief_assessments_have_exact_provenance": (
            (
                bool(snapshot_beliefs)
                and all(
                    assessment_has_provenance(item)
                    for item in snapshot_beliefs
                )
            )
            or (conditional_expectation and not snapshots)
        ),
        "belief_aggregate_references_context_and_visual_facts": all(
            bool((item.get("provenance") or {}).get("negative_visual_evidence_ids"))
            and set(
                (item.get("provenance") or {}).get("negative_visual_evidence_ids")
            ).issubset(set(
                (item.get("provenance") or {}).get("atomic_evidence_ids") or ()
            ))
            and len(
                (item.get("provenance") or {}).get("atomic_evidence_ids") or ()
            ) > len(
                (item.get("provenance") or {}).get("negative_visual_evidence_ids")
                or ()
            )
            for item in aggregates
        ),
    })
    if should_ask:
        raw = raw_lifecycle_gates or gates
        required = {
            "answer_confirmed",
            "objective_replaced",
            "route_invalidated",
            "canonical_state_committed",
            "ordered_accumulated_lifecycle",
            "canonical_action_transaction_closed",
            "post_replacement_objective_bound",
            "stop_v2_terminal_disposition",
            "stop_v2_exactly_one_terminal_command",
        }
        for name in required:
            result[f"belief_{name}"] = bool(raw.get(name))
        result["belief_required_lifecycle_complete"] = all(
            result[f"belief_{name}"] for name in required
        )
    return result, {
        "belief_snapshots": len(snapshots),
        "belief_ready_snapshots": len(ready),
        "belief_aggregates": len(aggregates),
        "belief_questions": len(belief_questions),
        "expected_ask": (
            "belief_conditional"
            if conditional_expectation
            else bool(expected_ask)
        ),
        "should_ask": should_ask,
    }


def terminal_conflict_veto_gates(
    events: list[dict], gates: dict[str, bool], diagnostics: dict | None = None,
) -> tuple[dict[str, bool], dict]:
    """Reject any STOP executed against a same-step conflicting aggregate."""
    conflict_steps = {
        int(event["step"])
        for event in events
        if event.get("event") == "terminal_evidence_recorded"
        and event.get("aggregate_relation") == "conflicts"
        and isinstance(event.get("step"), int)
    }
    violations = [
        event
        for event in events
        if event.get("event") in {
            "evidence_envelope_observed", "evidence_envelope_finalized"
        }
        and int(event.get("step", -1)) in conflict_steps
        and ((event.get("envelope") or {}).get("proposal") or {}).get("action")
        == "STOP"
        and (((event.get("envelope") or {}).get("execution") or {}).get(
            "disposition"
        ) == "executed")
    ]
    result = dict(gates)
    result["terminal_conflict_never_authorizes_stop"] = not violations
    merged = dict(diagnostics or {})
    merged.update({
        "terminal_conflict_steps": sorted(conflict_steps),
        "terminal_conflict_stop_violations": len(violations),
    })
    return result, merged


def geometry_neutrality_gates(
    events: list[dict], gates: dict[str, bool], expected_neutral: bool,
    diagnostics: dict | None = None,
) -> tuple[dict[str, bool], dict]:
    """Require incomplete footprint traversability to remain evidence-neutral."""
    serialized = [json.dumps(event, sort_keys=True) for event in events]
    neutral_count = sum(
        "persistent_footprint_traversability_unresolved" in event
        for event in serialized
    )
    stale_conflicts = sum(
        "persistent_footprint_has_no_traversable_cell" in event
        for event in serialized
    )
    result = dict(gates)
    result["geometry_missing_intersection_is_neutral"] = (
        stale_conflicts == 0
    )
    merged = dict(diagnostics or {})
    merged.update({
        "geometry_neutral_traversability_events": neutral_count,
        "geometry_stale_traversability_conflicts": stale_conflicts,
        "geometry_neutrality_expected": bool(expected_neutral),
    })
    return result, merged


def verdict(
    records: list[dict], planned: int, threshold: int,
    outcome_policy: str = "navigation_success",
) -> str:
    if any(not all(record["gates"].values()) for record in records):
        return "code_gate_failed"
    if len(records) < planned:
        return "partial"
    if outcome_policy == "vision_source_availability":
        return "level1_passed"
    successes = sum(record["metrics"]["success"] for record in records)
    if successes >= threshold:
        return "level1_passed"
    return "limited_existence" if successes else "navigation_feasibility_failed"


def write_summary(
    protocol: dict,
    artifacts: Path,
    records: list[dict],
    failure: str | None = None,
) -> dict:
    planned = protocol["design"]["planned_runs"]
    threshold = protocol["design"]["success_threshold"]
    result = verdict(
        records,
        planned,
        threshold,
        protocol.get("outcome_policy", "navigation_success"),
    )
    summary = {
        "protocol_id": protocol["protocol_id"],
        "status": (
            "passed"
            if result == "level1_passed"
            else "failed"
            if result != "partial" or failure
            else "partial"
        ),
        "verdict": result,
        "planned_runs": planned,
        "completed_runs": len(records),
        "success_threshold": threshold,
        "mechanism_successes": sum(
            record["metrics"]["success"] for record in records
        ),
        "records": records,
        "failure": failure,
        "maximum_claim": protocol["maximum_claim"],
    }
    experiment_root = artifacts / "experiments" / protocol["protocol_id"]
    experiment_root.mkdir(parents=True, exist_ok=True)
    (experiment_root / "trials.jsonl").write_text(
        "".join(json.dumps(record) + "\n" for record in records),
        encoding="utf-8",
    )
    (experiment_root / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    return summary


def checked_prefix(protocol: dict, artifacts: Path, item: dict) -> Path:
    selection = protocol["selection_contract"]
    summary = artifact_path(artifacts, selection["source_summary"])
    if hashlib.sha256(summary.read_bytes()).hexdigest() != selection[
        "source_summary_sha256"
    ]:
        raise RuntimeError("EXP072_SOURCE_SUMMARY_MISMATCH")
    path = artifact_path(artifacts, item["prefix_path"])
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != item[
        "prefix_sha256"
    ]:
        raise RuntimeError(f"EXP072_PREFIX_MISMATCH:{item['run_id']}")
    if len(path.read_text(encoding="utf-8").splitlines()) != item[
        "prefix_decisions"
    ]:
        raise RuntimeError(f"EXP072_PREFIX_COUNT_MISMATCH:{item['run_id']}")
    return path.resolve()


def load_metrics(run_root: Path, episode_id: str) -> dict:
    path = run_root / "metrics/stats_ep_ckpt_val_unseen_r0_w1.json"
    metrics = json.loads(path.read_text(encoding="utf-8"))[episode_id]
    return {
        key: metrics[key]
        for key in (
            "success",
            "oracle_success",
            "spl",
            "ndtw",
            "distance_to_goal",
            "steps_taken",
        )
    }


def operational_retry_eligible(protocol: dict, run_root: Path) -> bool:
    """Fail closed unless an incomplete Run contains a registered API/GPU marker."""
    if has_episode_end(run_root):
        return False
    markers = protocol.get("technical_retry", {}).get("eligible_log_markers", [])
    console = run_root / "logs/console.log"
    if not markers or not console.is_file():
        return False
    text = console.read_text(encoding="utf-8", errors="replace")
    return any(marker in text for marker in markers)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts-dir", type=Path, default=ROOT / "artifacts")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    protocol = load_protocol()
    items = plan(protocol)
    fingerprint = source_fingerprint(protocol)
    if fingerprint != protocol["code_snapshot"]["sha256"]:
        raise RuntimeError("EXP072_CODE_SNAPSHOT_MISMATCH")
    prefixes = {
        item["run_id"]: checked_prefix(protocol, args.artifacts_dir, item)
        for item in items
    }
    if args.dry_run:
        print(json.dumps(items, indent=2))
        return

    required_gpu = protocol["execution"]["required_environment"][
        "CUDA_VISIBLE_DEVICES"
    ]
    if os.environ.get("CUDA_VISIBLE_DEVICES") != required_gpu:
        raise RuntimeError("EXP072_GPU_BINDING_MISMATCH")
    if any(
        (args.artifacts_dir / "runs" / item["run_id"]).exists()
        for item in items
    ):
        raise RuntimeError("EXP072_RUN_ALREADY_EXISTS")

    experiment_root = args.artifacts_dir / "experiments" / protocol["protocol_id"]
    if experiment_root.exists():
        raise RuntimeError("EXP072_EXPERIMENT_ALREADY_EXISTS")
    experiment_root.mkdir(parents=True)
    (experiment_root / "protocol.json").write_text(
        json.dumps(protocol, indent=2) + "\n", encoding="utf-8"
    )
    (experiment_root / "source_manifest.json").write_text(
        json.dumps(
            {
                "sha256": fingerprint,
                "files": protocol["code_snapshot"]["files"],
                "units": [
                    {
                        "run_id": item["run_id"],
                        "prefix_sha256": item["prefix_sha256"],
                    }
                    for item in items
                ],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    records: list[dict] = []
    retries_remaining = protocol["resource_envelope"].get(
        "maximum_technical_retries", 0
    )
    for item in items:
        prefix = prefixes[item["run_id"]]
        overrides = resolved_condition_overrides(protocol, "mechanism", prefix)
        validate_resolved_config(protocol["treatment_contract"], overrides)
        actual_run_id = item["run_id"]
        run_root = args.artifacts_dir / "runs" / actual_run_id
        code = execute(
            protocol=protocol,
            episode_id=item["episode_id"],
            condition="mechanism",
            run_id=item["run_id"],
            trial_index=item["trial_index"],
            artifacts=args.artifacts_dir,
            prefix_path=prefix,
            resolved_overrides=overrides,
        )
        if (
            (code != 0 or not has_episode_end(run_root))
            and retries_remaining
            and operational_retry_eligible(protocol, run_root)
        ):
            retries_remaining -= 1
            actual_run_id = f'{item["run_id"]}-retry1'
            run_root = args.artifacts_dir / "runs" / actual_run_id
            code = execute(
                protocol=protocol,
                episode_id=item["episode_id"],
                condition="mechanism",
                run_id=actual_run_id,
                trial_index=item["trial_index"],
                artifacts=args.artifacts_dir,
                prefix_path=prefix,
                resolved_overrides=overrides,
            )
        if code != 0 or not has_episode_end(run_root):
            write_summary(
                protocol,
                args.artifacts_dir,
                records,
                f"operational_failure:{actual_run_id}",
            )
            raise RuntimeError(
                "EXP072_OPERATIONAL_FAILURE_PARTIAL_ARTIFACTS_RETAINED"
            )
        if source_fingerprint(protocol) != fingerprint:
            write_summary(
                protocol, args.artifacts_dir, records, "runtime_source_changed"
            )
            raise RuntimeError("EXP072_RUNTIME_SOURCE_CHANGED")

        treatment = write_run_evaluation(protocol, run_root)
        trace = run_root / "traces/episode_trace.jsonl"
        events = [
            json.loads(line)
            for line in trace.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        gates = architecture_gates(
            events,
            treatment,
            accumulated_evidence=(
                protocol["treatment_contract"]["state_semantics"].get(
                    "lifecycle_timing"
                )
                == "ordered_accumulated_evidence"
            ),
            stop_v2=bool(
                protocol["treatment_contract"]["state_semantics"].get(
                    "stop_v2_policy"
                )
            ),
        )
        gate_diagnostics = None
        if protocol.get("lifecycle_gate_policy") == "conditional_on_quorum":
            gates, gate_diagnostics = conditional_vision_delivery_gates(
                events, gates,
                require_legacy_vision=not protocol.get("atomic_visual_gate", False),
            )
        if protocol.get("atomic_visual_gate") is True:
            gates, gate_diagnostics = atomic_visual_gates(
                events, gates, gate_diagnostics, protocol
            )
        if protocol.get("belief_ask_gate") is True:
            expected_ask = (
                None
                if protocol.get("belief_ask_expectation") == "conditional"
                else bool(item.get("expected_ask"))
            )
            gates, belief_diagnostics = belief_ask_gates(
                events,
                gates,
                expected_ask=expected_ask,
                raw_lifecycle_gates=(
                    (gate_diagnostics or {}).get("raw_lifecycle_gates")
                ),
            )
            gate_diagnostics = {
                **(gate_diagnostics or {}),
                **belief_diagnostics,
            }
        if protocol.get("terminal_conflict_veto_gate") is True:
            gates, gate_diagnostics = terminal_conflict_veto_gates(
                events, gates, gate_diagnostics
            )
        if protocol.get("geometry_neutrality_gate") is True:
            gates, gate_diagnostics = geometry_neutrality_gates(
                events,
                gates,
                bool(item.get("expected_neutral_traversability")),
                gate_diagnostics,
            )
        records.append(
            {
                "run_id": actual_run_id,
                "replicate": item["replicate"],
                "episode_id": item["episode_id"],
                "source_normal_run": item["normal_run"],
                "source_injected_run": item["injected_run"],
                "gates": gates,
                "gate_diagnostics": gate_diagnostics,
                "terminal_dispositions": [
                    event.get("final_disposition")
                    for event in events
                    if event.get("final_disposition")
                ],
                "metrics": load_metrics(run_root, item["episode_id"]),
            }
        )
        summary = write_summary(protocol, args.artifacts_dir, records)
        print(
            json.dumps(
                {
                    "completed_runs": len(records),
                    "latest": records[-1],
                    "verdict": summary["verdict"],
                },
                indent=2,
            ),
            flush=True,
        )
        if not all(gates.values()):
            raise RuntimeError(f"EXP072_CODE_GATE_FAILED:{item['run_id']}")
    print(
        json.dumps(
            write_summary(protocol, args.artifacts_dir, records), indent=2
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
