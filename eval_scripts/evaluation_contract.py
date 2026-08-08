"""L0 contract for composing a three-condition evaluation from Run evidence."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from statistics import mean


CONDITIONS = ("normal", "injected", "mechanism")
METRICS = ("success", "spl", "ndtw", "distance_to_goal", "path_length", "steps_taken")


def validate_evaluation_contract(protocol: dict) -> dict:
    contract = protocol.get("evaluation_contract")
    if not isinstance(contract, dict):
        raise ValueError("protocol requires evaluation_contract")
    if contract.get("schema_version") != 1:
        raise ValueError("evaluation_contract.schema_version must be 1")
    if tuple(contract.get("unit_key", ())) != ("replicate", "episode_id"):
        raise ValueError("evaluation_contract.unit_key must be [replicate, episode_id]")
    if not isinstance(contract.get("expected_units"), int) or contract["expected_units"] < 1:
        raise ValueError("evaluation_contract.expected_units must be positive")
    conditions = contract.get("conditions", {})
    if set(conditions) != set(CONDITIONS):
        raise ValueError("evaluation_contract conditions must be exactly normal, injected, mechanism")
    for name, source in conditions.items():
        missing = {"source_protocol", "source_condition", "frozen", "expected_runs"} - set(source)
        if missing:
            raise ValueError(f"{name} source missing: {', '.join(sorted(missing))}")
        if source["source_condition"] not in CONDITIONS:
            raise ValueError(f"{name} has invalid source_condition")
        if not isinstance(source["expected_runs"], int) or source["expected_runs"] < 1:
            raise ValueError(f"{name}.expected_runs must be positive")
    comparison = contract.get("primary_comparison", {})
    if comparison.get("treatment") not in conditions or comparison.get("control") not in conditions:
        raise ValueError("primary_comparison must reference registered conditions")
    if comparison["treatment"] == comparison["control"]:
        raise ValueError("primary_comparison treatment and control must differ")
    if not isinstance(contract.get("excluded_roles"), list):
        raise ValueError("evaluation_contract.excluded_roles must be a list")
    return contract


def _sha256(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def _records_from_summary(summary: dict) -> list[dict]:
    return summary.get("records", []) if isinstance(summary.get("records"), list) else []


def _load_source_records(experiments_root: Path, protocol_id: str) -> tuple[list[dict], Path]:
    directory = experiments_root / protocol_id
    summary_path = directory / "summary.json"
    if not summary_path.is_file():
        raise ValueError(f"source protocol {protocol_id} has no summary.json")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    records = _records_from_summary(summary)
    trials_path = directory / "trials.jsonl"
    if not records and trials_path.is_file():
        records = [json.loads(line) for line in trials_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return records, summary_path


def _unit(record: dict) -> tuple[int, str]:
    return int(record.get("replicate", 1)), str(record["episode_id"])


def _metrics(record: dict) -> dict:
    nested = record.get("metrics")
    return nested if isinstance(nested, dict) else record


def _condition_summary(records: list[dict]) -> dict:
    metrics = [_metrics(record) for record in records]
    result = {"n": len(records), "successes": sum(float(item.get("success", 0)) for item in metrics)}
    for metric in METRICS[1:]:
        values = [float(item[metric]) for item in metrics if item.get(metric) is not None]
        result[f"mean_{metric}"] = mean(values) if len(values) == len(metrics) and values else None
    return result


def materialize_evaluation_summary(
    protocol: dict,
    summary: dict,
    experiments_root: Path,
    require_complete: bool = True,
) -> dict:
    contract = validate_evaluation_contract(protocol)
    current_protocol = protocol["protocol_id"]
    current_records = _records_from_summary(summary)
    excluded_roles = set(contract.get("excluded_roles", []))
    selected = {}
    sources = {}

    for condition, spec in contract["conditions"].items():
        if spec["source_protocol"] == current_protocol:
            records = current_records
            source_path = None
        else:
            records, source_path = _load_source_records(experiments_root, spec["source_protocol"])
        episode_ids = {str(item) for item in spec.get("episode_ids", [])}
        replicates = {int(item) for item in spec.get("replicates", [])}
        rows = [
            record for record in records
            if record.get("condition") == spec["source_condition"]
            and (not episode_ids or str(record.get("episode_id")) in episode_ids)
            and (not replicates or int(record.get("replicate", 1)) in replicates)
            and record.get("role") not in excluded_roles
        ]
        if require_complete and len(rows) != spec["expected_runs"]:
            raise ValueError(f"{condition} expected {spec['expected_runs']} Runs, found {len(rows)}")
        units = [_unit(record) for record in rows]
        if len(units) != len(set(units)):
            raise ValueError(f"{condition} has duplicate evaluation units")
        selected[condition] = {_unit(record): record for record in rows}
        sources[condition] = {
            **spec,
            "artifact": str(source_path) if source_path else "current_protocol_records",
            "artifact_sha256": _sha256(source_path) if source_path else None,
            "actual_runs": len(rows),
        }

    common_units = set.intersection(*(set(rows) for rows in selected.values()))
    expected_units = int(contract["expected_units"])
    integrity_valid = len(common_units) == expected_units and all(set(rows) == common_units for rows in selected.values())
    if require_complete and not integrity_valid:
        raise ValueError(f"paired evaluation expected {expected_units} complete units, found {len(common_units)}")

    paired_results = {}
    for replicate, episode_id in sorted(common_units):
        paired_results[f"r{replicate}-ep{episode_id}"] = {
            condition: {**_metrics(selected[condition][(replicate, episode_id)]), "run_id": selected[condition][(replicate, episode_id)].get("run_id")}
            for condition in CONDITIONS
        }
    treatment = contract["primary_comparison"]["treatment"]
    control = contract["primary_comparison"]["control"]
    deltas = [
        float(_metrics(selected[treatment][unit]).get("success", 0)) - float(_metrics(selected[control][unit]).get("success", 0))
        for unit in common_units
    ]
    mechanism_records = list(selected["mechanism"].values())
    if "mechanism_lifecycle" not in summary:
        lifecycles = [record.get("treatment", {}).get("lifecycle") or record.get("lifecycle", {}) for record in mechanism_records]
        summary["mechanism_lifecycle"] = {
            "opportunity_runs": sum(bool(item.get("opportunity") or item.get("mismatch_opportunity")) for item in lifecycles),
            "activated_runs": sum(bool(item.get("activation") or item.get("mismatch_activated")) for item in lifecycles),
            "authority_violations": sum(int(record.get("treatment", {}).get("authority_violations", 0)) for record in mechanism_records),
        }
    summary.update({
        "evaluation_contract": contract,
        "condition_sources": sources,
        "condition_summary": {
            condition: {**_condition_summary(list(rows.values())), "experiment_id": sources[condition]["source_protocol"]}
            for condition, rows in selected.items()
        },
        "paired_episode_results": paired_results,
        "primary": {
            **summary.get("primary", {}),
            "paired_wins": sum(delta > 0 for delta in deltas),
            "paired_losses": sum(delta < 0 for delta in deltas),
            "paired_ties": sum(delta == 0 for delta in deltas),
            "success_delta_mechanism_minus_injected": sum(deltas),
        },
        "evaluation_integrity": {
            "valid": integrity_valid,
            "expected_paired_units": expected_units,
            "complete_paired_units": len(common_units),
            "conditions": list(CONDITIONS),
        },
    })
    return summary


if __name__ == "__main__":
    protocol_path = Path(sys.argv[1])
    validate_evaluation_contract(json.loads(protocol_path.read_text(encoding="utf-8")))
