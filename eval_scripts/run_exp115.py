#!/usr/bin/env python3
"""Deterministic registered verification of the production STOP-v2 workflow."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

from eval_scripts.exp009_common import ROOT
from vlnce_baselines.evidence.contracts import (
    ActionProposal,
    DecisionKind,
    EvidenceItem,
    EvidenceLevel,
    EvidenceModality,
    EvidenceRelation,
    EvidenceStatus,
    ExecutionDisposition,
)
from vlnce_baselines.evidence.terminal_stop_dispatcher import (
    TerminalStopEnforcementDispatcher,
)
from vlnce_baselines.evidence.terminal_stop_policy import (
    TerminalSelectiveDecisionGate,
)
from vlnce_baselines.workflows.terminal_stop_enforcement_workflow import (
    TerminalStopEnforcementWorkflow,
)
from vlnce_baselines.workflows.terminal_stop_runtime_projection import (
    TerminalStopRuntimeProjection,
)


PROTOCOL_PATH = Path(
    os.environ.get(
        "MIS_VLN_PROTOCOL_PATH",
        ROOT / "experiment_protocols/exp115_stop_v2_deterministic.json",
    )
)


def fingerprint(protocol: dict) -> str:
    digest = hashlib.sha256()
    for relative in protocol["code_snapshot"]["files"]:
        digest.update(relative.encode())
        digest.update((ROOT / relative).read_bytes())
    return digest.hexdigest()


def item(episode: str, sequence: int, predicate: str, *, relation=None, **observation):
    return EvidenceItem(
        evidence_id=f"evidence:{episode}:{sequence}",
        episode_id=episode,
        step=sequence,
        node_id=f"terminal:{episode}",
        source_modality=EvidenceModality.VISION,
        evidence_level=EvidenceLevel.DERIVED,
        producer="exp115_deterministic_fixture",
        claim={"subject": "target", "predicate": predicate, "object": "goal"},
        relation=relation or EvidenceRelation.SUPPORTS,
        status=EvidenceStatus.CONFIRMED,
        observation=observation,
        provenance={
            "fresh": True,
            "fixture": "registered_counterexample",
            "source_image_sha256": f"fixture-frame-{sequence}",
        },
    )


def proposal(episode: str, sequence: int, evidence: tuple[EvidenceItem, ...]):
    return ActionProposal(
        proposal_id=f"proposal:{episode}:{sequence}",
        episode_id=episode,
        step=sequence,
        decision_kind=DecisionKind.VISION_ACTION,
        action="STOP",
        parameters={"target": "goal"},
        evidence_ids=tuple(fact.evidence_id for fact in evidence),
        belief_id=f"belief:{episode}:{sequence}",
        expected_outcome={"status": "episode_terminal"},
        producer="exp115_deterministic_fixture",
    )


def workflow(*, benchmark: bool):
    return TerminalStopEnforcementWorkflow(
        gate=TerminalSelectiveDecisionGate(),
        dispatcher=TerminalStopEnforcementDispatcher(),
        max_attempts=3,
        benchmark_best_effort=benchmark,
    )


def evaluate_sequence(name: str, *, benchmark: bool, evidence_by_attempt: list[tuple]):
    owner = workflow(benchmark=benchmark)
    trace = []
    simulated_stop_dispatches = 0
    final = None
    for sequence, evidence in enumerate(evidence_by_attempt, 1):
        candidate = proposal(name, sequence, evidence)
        directive = owner.evaluate_stop(
            proposal=candidate,
            evidence_items=evidence,
        )
        control = TerminalStopRuntimeProjection.project(directive)
        if directive.execution.disposition == ExecutionDisposition.EXECUTED:
            simulated_stop_dispatches += 1
        elif control.queue_environment_stop:
            simulated_stop_dispatches += 1
        trace.append(
            {
                "event": "terminal_attempt_disposition",
                "scenario": name,
                "proposal_id": candidate.proposal_id,
                "attempt_number": directive.attempt_count,
                "evidence_newness_basis": list(
                    directive.evidence_newness_basis
                ),
                "gate_decision": directive.gate_result.decision,
                "support_status": directive.gate_result.support_status,
                "reason_codes": list(directive.gate_result.reason_codes),
                "supporting_evidence_ids": list(
                    directive.supporting_evidence_ids
                ),
                "conflicting_evidence_ids": list(
                    directive.gate_result.conflicting_evidence_ids
                ),
                "execution_disposition": directive.execution.disposition,
                "corrective_action": directive.corrective_action,
                "final_disposition": directive.final_disposition,
                "queue_environment_stop": control.queue_environment_stop,
            }
        )
        final = directive
    metrics = owner.apply_terminal_result(
        {"success": 1.0, "spl": 1.0, "sdtw": 1.0},
        directive=final,
    )
    return trace, final, simulated_stop_dispatches, metrics


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts-dir", type=Path, default=ROOT / "artifacts")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    current_fingerprint = fingerprint(protocol)
    if current_fingerprint != protocol["code_snapshot"]["sha256"]:
        raise RuntimeError("EXP115_CODE_SNAPSHOT_MISMATCH")
    if args.dry_run:
        print(json.dumps({"protocol_id": protocol["protocol_id"], "status": "ready"}))
        return

    root = args.artifacts_dir / "experiments" / protocol["protocol_id"]
    if root.exists():
        raise RuntimeError("EXP115_EXPERIMENT_ALREADY_EXISTS")
    root.mkdir(parents=True)
    (root / "protocol.json").write_text(
        json.dumps(protocol, indent=2) + "\n", encoding="utf-8"
    )

    supported = [
        (
            item("supported", 1, "target_visible"),
            item("supported", 1, "terminal_relation_matches"),
        )
    ]
    residual = [
        (item("residual", sequence, "target_visible"),)
        for sequence in (1, 2, 3)
    ]
    contradicted = [
        (item("contradicted", 1, "target_visible"),),
        (item("contradicted", 2, "target_visible"),),
        (item("contradicted", 3, "wrong_target"),),
    ]
    repeated_fact = item("repeated", 1, "target_visible")
    repeated = [(repeated_fact,), (repeated_fact,), (repeated_fact,)]
    definitions = (
        ("supported", True, supported, "evidence_supported", 1, 1),
        (
            "benchmark_residual",
            True,
            residual,
            "best_effort_residual_uncertainty",
            3,
            1,
        ),
        (
            "real_world_residual",
            False,
            residual,
            "terminal_verification_safe_failure",
            3,
            1,
        ),
        (
            "contradicted",
            True,
            contradicted,
            "terminal_verification_contradicted",
            3,
            1,
        ),
        ("unchanged_evidence", True, repeated, None, 1, 0),
    )
    events = []
    records = []
    for name, benchmark, sequence, expected_final, expected_attempts, expected_stops in definitions:
        scenario_events, final, stop_count, metrics = evaluate_sequence(
            name, benchmark=benchmark, evidence_by_attempt=sequence
        )
        events.extend(scenario_events)
        gates = {
            "attempt_count": final.attempt_count == expected_attempts,
            "final_disposition": final.final_disposition == expected_final,
            "exactly_once_stop": stop_count == expected_stops,
            "failure_metrics_forced_zero": (
                metrics["success"] == 0.0
                if expected_final
                in {
                    "terminal_verification_contradicted",
                    "terminal_verification_safe_failure",
                }
                else metrics["success"] == 1.0
            ),
        }
        records.append(
            {
                "scenario": name,
                "benchmark_best_effort": benchmark,
                "attempt_count": final.attempt_count,
                "final_disposition": final.final_disposition,
                "environment_stop_dispatches": stop_count,
                "metrics": metrics,
                "gates": gates,
            }
        )
    passed = all(all(record["gates"].values()) for record in records)
    (root / "trace.jsonl").write_text(
        "".join(json.dumps(event) + "\n" for event in events),
        encoding="utf-8",
    )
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
        raise RuntimeError("EXP115_DETERMINISTIC_GATE_FAILED")


if __name__ == "__main__":
    main()
