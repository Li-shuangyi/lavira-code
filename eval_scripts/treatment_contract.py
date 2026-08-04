"""Machine-check registered treatment configuration and delivery evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


class TreatmentContractError(RuntimeError):
    pass


def canonical_run_id(run_id: str) -> str:
    """Return the pre-registered Run identity for a bounded retry directory."""
    stem, separator, retry = run_id.rpartition("-retry")
    return stem if separator and retry.isdigit() else run_id


def contract_hash(contract: dict) -> str:
    payload = json.dumps(contract, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def override_map(overrides: Iterable[str]) -> dict[str, str]:
    values = list(overrides)
    if len(values) % 2:
        raise TreatmentContractError("CONFIG_OVERRIDE_ODD_LENGTH")
    return dict(zip(values[::2], values[1::2]))


def validate_contract(contract: dict) -> None:
    required = {
        "schema_version", "condition", "required_config", "state_semantics",
        "pilot_run_ids", "required_lifecycle",
    }
    missing = sorted(required - contract.keys())
    if missing:
        raise TreatmentContractError(
            "CONTRACT_MISSING_FIELDS:" + ",".join(missing)
        )
    if contract["schema_version"] != 1:
        raise TreatmentContractError("CONTRACT_SCHEMA_UNSUPPORTED")
    if not contract["pilot_run_ids"] or not contract["required_lifecycle"]:
        raise TreatmentContractError("CONTRACT_EMPTY_DELIVERY_GATE")
    semantics = contract["state_semantics"]
    if semantics.get("relevance_landmark_role") not in {
        "original_landmark", "injected_landmark",
    } or semantics.get("observation_target_role") not in {
        "original_landmark", "injected_landmark",
    }:
        raise TreatmentContractError("CONTRACT_INVALID_STATE_ROLE")
    configured_role = contract["required_config"].get(
        "LANDMARK_NOT_OBSERVED.RELEVANCE_LANDMARK_ROLE"
    )
    if configured_role != semantics["relevance_landmark_role"]:
        raise TreatmentContractError("CONTRACT_STATE_CONFIG_MISMATCH")
    if semantics.get("replay_todo_landmark_role"):
        if (
            semantics.get("replay_evidence_policy")
            != "no_treatment_authority"
            or contract["required_config"].get(
                "DECISION_REPLAY.SUBSTITUTE_TODO_LANDMARK"
            ) != "True"
        ):
            raise TreatmentContractError(
                "CONTRACT_REPLAY_SUBSTITUTION_POLICY_MISMATCH"
            )


def validate_resolved_config(contract: dict, overrides: Iterable[str]) -> None:
    validate_contract(contract)
    actual = override_map(overrides)
    mismatches = {
        key: {"expected": str(expected), "actual": actual.get(key)}
        for key, expected in contract["required_config"].items()
        if actual.get(key) != str(expected)
    }
    if mismatches:
        raise TreatmentContractError(
            "CONFIG_MISMATCH:" + json.dumps(mismatches, sort_keys=True)
        )


def _events(trace_path: Path) -> list[dict]:
    if not trace_path.is_file():
        return []
    return [
        json.loads(line)
        for line in trace_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _matches(event: dict, requirement: dict) -> bool:
    return event.get("event") == requirement["event"] and all(
        event.get(key) == value
        for key, value in requirement.get("where", {}).items()
    )


def evaluate_run(protocol: dict, run_dir: Path) -> dict:
    contract = protocol["treatment_contract"]
    validate_contract(contract)
    manifest_path = run_dir / "manifest.json"
    if not run_dir.exists():
        return {
            "schema_version": 1,
            "protocol_id": protocol["protocol_id"],
            "run_id": run_dir.name,
            "condition": contract["condition"],
            "contract_hash": contract_hash(contract),
            "status": "pending",
            "operational_complete": False,
            "contract_valid": False,
            "delivery_required": canonical_run_id(run_dir.name) in contract["pilot_run_ids"],
            "treatment_delivered": False,
            "lifecycle": {
                requirement["name"]: False
                for requirement in contract["required_lifecycle"]
            },
            "authority_violations": 0,
            "failures": [],
        }
    manifest = (
        json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest_path.is_file() else {}
    )
    resolved_config = override_map(
        manifest.get("run", {}).get("config_overrides", [])
    ) if manifest else {}
    events = _events(run_dir / "traces" / "episode_trace.jsonl")
    failures = []
    try:
        validate_resolved_config(
            contract,
            manifest.get("run", {}).get("config_overrides", []),
        )
    except TreatmentContractError as error:
        failures.append(str(error))

    starts = [event for event in events if event.get("event") == "episode_start"]
    if len(starts) != 1:
        failures.append("EPISODE_START_COUNT_MISMATCH")
    else:
        start = starts[0]
        injection = start.get("instruction_injection", {}).get("injection") or {}
        detector = start.get("landmark_not_observed_detector", {})
        roles = {
            "original_landmark": injection.get("original_landmark"),
            "injected_landmark": injection.get("injected_landmark"),
        }
        semantics = contract["state_semantics"]
        expected_relevance = roles.get(semantics["relevance_landmark_role"])
        expected_observation = roles.get(semantics["observation_target_role"])
        if detector.get("relevance_landmark") != expected_relevance:
            failures.append("STATE_RELEVANCE_LANDMARK_MISMATCH")
        if detector.get("landmark") != expected_observation:
            failures.append("STATE_OBSERVATION_TARGET_MISMATCH")
        todo_role = semantics.get("replay_todo_landmark_role")
        if todo_role:
            substitution = start.get("decision_replay", {}).get(
                "todo_landmark_substitution"
            )
            if (
                todo_role != "injected_landmark"
                or substitution != {
                    "original": roles["original_landmark"],
                    "injected": roles["injected_landmark"],
                }
            ):
                failures.append("STATE_REPLAY_TODO_SUBSTITUTION_MISMATCH")

    lifecycle = {
        requirement["name"]: any(_matches(event, requirement) for event in events)
        for requirement in contract["required_lifecycle"]
    }
    authority_violations = sum(
        event.get("event") == "authority_contract_violation" for event in events
    )
    operational_complete = any(
        event.get("event") == "episode_end" for event in events
    )
    delivery_required = canonical_run_id(run_dir.name) in contract["pilot_run_ids"]
    contract_valid = not failures and authority_violations == 0
    delivered = delivery_required and (
        not failures and all(lifecycle.values()) and authority_violations == 0
    )
    if failures:
        status = "invalid"
    elif delivered:
        status = "delivered"
    elif delivery_required and operational_complete:
        status = "not_delivered"
        failures.append("REQUIRED_LIFECYCLE_INCOMPLETE")
    elif operational_complete:
        status = "contract_valid"
    else:
        status = "pending"
    return {
        "schema_version": 1,
        "protocol_id": protocol["protocol_id"],
        "run_id": run_dir.name,
        "condition": contract["condition"],
        "contract_hash": contract_hash(contract),
        "status": status,
        "operational_complete": operational_complete,
        "contract_valid": contract_valid,
        "resolved_config": resolved_config,
        "delivery_required": delivery_required,
        "treatment_delivered": delivered,
        "lifecycle": lifecycle,
        "authority_violations": authority_violations,
        "failures": failures,
    }


def write_run_evaluation(protocol: dict, run_dir: Path) -> dict:
    result = evaluate_run(protocol, run_dir)
    target = run_dir / "treatment_delivery.json"
    temporary = target.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(target)
    return result


def population_gate(protocol: dict, runs_root: Path) -> dict:
    contract = protocol["treatment_contract"]
    pilots = []
    for run_id in contract["pilot_run_ids"]:
        candidates = [runs_root / run_id]
        candidates.extend(sorted(runs_root.glob(f"{run_id}-retry*")))
        completed = [
            evaluate_run(protocol, candidate)
            for candidate in candidates
            if candidate.exists()
        ]
        pilots.append(
            next(
                (item for item in reversed(completed) if item["operational_complete"]),
                completed[-1] if completed else evaluate_run(protocol, runs_root / run_id),
            )
        )
    complete = [item for item in pilots if item["operational_complete"]]
    invalid = [item for item in pilots if item["status"] == "invalid"]
    delivered = [item for item in pilots if item["treatment_delivered"]]
    if invalid:
        status = "failed"
        reason = "PILOT_CONTRACT_INVALID"
    elif len(complete) < len(pilots):
        status = "pending"
        reason = "PILOTS_INCOMPLETE"
    elif not delivered:
        status = "failed"
        reason = "PILOT_TREATMENT_NOT_DELIVERED"
    elif any(item["authority_violations"] for item in pilots):
        status = "failed"
        reason = "PILOT_AUTHORITY_VIOLATION"
    else:
        status = "passed"
        reason = None
    return {
        "schema_version": 1,
        "protocol_id": protocol["protocol_id"],
        "contract_hash": contract_hash(contract),
        "status": status,
        "reason": reason,
        "completed_pilots": len(complete),
        "delivered_pilots": len(delivered),
        "pilots": pilots,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("protocol", "run", "gate"))
    parser.add_argument("protocol", type=Path)
    parser.add_argument("target", type=Path, nargs="?")
    args = parser.parse_args()
    protocol = json.loads(args.protocol.read_text(encoding="utf-8"))
    validate_contract(protocol["treatment_contract"])
    if args.command == "protocol":
        result = {
            "protocol_id": protocol["protocol_id"],
            "contract_hash": contract_hash(protocol["treatment_contract"]),
            "status": "valid",
        }
    elif args.command == "run":
        if args.target is None:
            parser.error("run requires a Run directory")
        result = write_run_evaluation(protocol, args.target)
    else:
        if args.target is None:
            parser.error("gate requires an artifacts/runs directory")
        result = population_gate(protocol, args.target)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
