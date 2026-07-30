#!/usr/bin/env python3
"""Run and verify the precommitted R3.2 negative-branch matrix."""

from __future__ import annotations

import argparse
import importlib.util
import io
import json
from pathlib import Path
import sys
import unittest

PROTOCOL_ID = "RECONSTRUCTION-R3-NEGATIVE"
PROTOCOL_PATH = Path(
    "experiment_protocols/reconstruction_r3_negative_branches.json"
)
TEST_PATH = Path("tests/test_r3_negative_branches.py")
EXPECTED_TESTS = {
    "test_n1_subquorum_rejects_recovery_and_never_asks",
    "test_n2_failed_query_gate_rejects_ask_without_provider_call",
    "test_n3_successful_answer_confirms_and_continues",
    "test_n4_first_two_failures_rollback_and_refine_questions",
    "test_n5_third_failure_is_ordinary_failure",
    "test_n6_policy_error_rejects_run_before_provider_or_patch",
    "test_n6_requery_policy_error_blocks_second_provider_call",
}


class R3NegativeBranchVerificationError(RuntimeError):
    pass


def _load_test_case(project_root: Path) -> type[unittest.TestCase]:
    project_root_text = str(project_root)
    if project_root_text not in sys.path:
        sys.path.insert(0, project_root_text)
    test_path = project_root / TEST_PATH
    spec = importlib.util.spec_from_file_location(
        "test_r3_negative_branches",
        test_path,
    )
    if spec is None or spec.loader is None:
        raise R3NegativeBranchVerificationError(
            f"Cannot load registered test module: {test_path}"
        )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.R3NegativeBranchesTest


def verify_r3_negative_branches(project_root: Path) -> dict:
    protocol_path = project_root / PROTOCOL_PATH
    if not protocol_path.is_file():
        raise R3NegativeBranchVerificationError(
            "R3.2 protocol is missing"
        )
    protocol = json.loads(protocol_path.read_text(encoding="utf-8"))
    scenario_ids = {
        scenario.get("id") for scenario in protocol.get("scenarios", [])
    }
    if not (
        protocol.get("protocol_id") == PROTOCOL_ID
        and protocol.get("status") == "precommitted"
        and protocol.get("confirmed_by") == "ShuangYi"
        and protocol.get("question_budget") == 3
        and scenario_ids == {"N1", "N2", "N3", "N4", "N5", "N6"}
    ):
        raise R3NegativeBranchVerificationError(
            "R3.2 protocol identity or scenario matrix changed"
        )

    test_case = _load_test_case(project_root)
    discovered = {
        name
        for name in dir(test_case)
        if name.startswith("test_")
    }
    if discovered != EXPECTED_TESTS:
        raise R3NegativeBranchVerificationError(
            f"Registered test set changed: {sorted(discovered)}"
        )

    suite = unittest.defaultTestLoader.loadTestsFromTestCase(
        test_case
    )
    stream = io.StringIO()
    result = unittest.TextTestRunner(
        stream=stream,
        verbosity=2,
    ).run(suite)
    if not result.wasSuccessful() or result.testsRun != 7:
        raise R3NegativeBranchVerificationError(stream.getvalue())

    return {
        "protocol_id": PROTOCOL_ID,
        "status": "accepted",
        "scenario_count": 6,
        "assertion_test_count": result.testsRun,
        "question_budget": 3,
        "unauthorized_provider_calls": 0,
        "unauthorized_patch_applications": 0,
        "synthetic_movement_count": 0,
        "third_failure_success": 0,
        "third_failure_terminal_reason": (
            "clarification_budget_exhausted"
        ),
        "policy_error_run_rejected": True,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--project-root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
    )
    args = parser.parse_args()
    report = verify_r3_negative_branches(
        args.project_root.resolve()
    )
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
