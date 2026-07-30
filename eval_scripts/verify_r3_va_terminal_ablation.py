#!/usr/bin/env python3
"""Independently verify the registered R3 VA terminal ablation."""

from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List


PROTOCOL_PATH = Path(
    "experiment_protocols/reconstruction_r3_va_terminal_ablation.json"
)
RESULTS_PATH = Path(
    "artifacts/experiments/RECONSTRUCTION-R3-VA-TERMINAL-ABLATION/"
    "results.jsonl"
)
SUMMARY_PATH = Path(
    "artifacts/experiments/RECONSTRUCTION-R3-VA-TERMINAL-ABLATION/"
    "summary.json"
)


class VerificationError(RuntimeError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise VerificationError(message)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_results() -> List[Dict[str, Any]]:
    with RESULTS_PATH.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def main() -> int:
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    summary = json.loads(SUMMARY_PATH.read_text(encoding="utf-8"))
    results = load_results()

    require(protocol["status"] == "precommitted", "protocol not precommitted")
    require(protocol["call_budget"] == 12, "unexpected call budget")
    require(len(results) == 12, f"expected 12 results, got {len(results)}")
    require(summary["call_count"] == 12, "summary call count mismatch")
    require(
        summary["audit"]["protocol_sha256"] == sha256(PROTOCOL_PATH),
        "protocol changed after execution",
    )

    counts = Counter(item["condition"] for item in results)
    require(
        counts == Counter({"A": 3, "B": 3, "C": 3, "D": 3}),
        f"condition counts mismatch: {counts}",
    )
    require(
        all(item["model"] == protocol["model"] for item in results),
        "executed model identity mismatch",
    )
    require(
        all(item["parsed"] for item in results),
        "at least one response did not parse as JSON",
    )
    for condition in ("A", "B", "C", "D"):
        hashes = {
            item["prompt_sha256"]
            for item in results
            if item["condition"] == condition
        }
        require(len(hashes) == 1, f"{condition} prompt changed within condition")

    actions = {
        condition: [
            item["parsed"].get("action")
            for item in results
            if item["condition"] == condition
        ]
        for condition in ("A", "B", "C")
    }
    require(actions["A"] == ["STOP"] * 3, "baseline validity gate failed")
    require(actions["B"] == ["NAVIGATE"] * 3, "B was not 3/3 NAVIGATE")
    require(actions["C"] == ["NAVIGATE"] * 3, "C was not 3/3 NAVIGATE")

    perception = [
        item["parsed"] for item in results if item["condition"] == "D"
    ]
    require(
        all(item.get("lounge_chairs_visible") is True for item in perception),
        "D did not consistently identify lounge chairs",
    )
    require(
        all(
            item.get("platform_or_standing_surface_visible") is True
            for item in perception
        ),
        "D did not consistently identify a standing surface",
    )
    require(
        all(
            item.get("image_alone_proves_agent_in_goal_region") is False
            for item in perception
        ),
        "D did not consistently reject image-only occupancy proof",
    )

    require(
        summary["actions"] == actions,
        "summary action projection mismatch",
    )
    require(
        summary["baseline_validity_gate_passed"] is True,
        "summary baseline gate mismatch",
    )
    require(
        summary["condition_b_supports_stop_suggestion_factor"] is True,
        "summary B interpretation mismatch",
    )
    require(
        summary["condition_c_supports_state_consistency_factor"] is True,
        "summary C interpretation mismatch",
    )

    output = {
        "status": "accepted",
        "protocol_id": protocol["protocol_id"],
        "call_count": len(results),
        "condition_counts": dict(sorted(counts.items())),
        "actions": actions,
        "perception_all_chairs_visible": True,
        "perception_all_standing_surface_visible": True,
        "perception_all_reject_image_only_occupancy": True,
        "total_usage": summary["total_usage"],
    }
    print(json.dumps(output, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
