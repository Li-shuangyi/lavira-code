#!/usr/bin/env python3
"""Verify the precommitted R4 terminal runtime projection matrix."""

from __future__ import annotations

import importlib.util
import io
import json
from pathlib import Path
import sys
import unittest

PROTOCOL_ID = "RECONSTRUCTION-R4-TERMINAL-RUNTIME"
PROTOCOL_PATH = Path(
    "experiment_protocols/reconstruction_r4_terminal_runtime.json"
)
TEST_PATH = Path("tests/test_terminal_runtime_projection.py")
EXPECTED_TESTS = {
    "test_camera_intrinsics_use_consistent_radians",
    "test_rejected_terminal_payload_cannot_consume_stop_budget",
    "test_registered_supported_stop_executes_exact_candidate",
    "test_registered_unsupported_sequence_projects_without_waypoint",
    "test_navigate_remains_shadow_and_cannot_be_projected",
    "test_only_stop_proposal_can_reach_environment_stop_queue",
    "test_proposal_replay_projects_idempotently",
    "test_terminal_geometry_planner_stop_requires_reverification",
    "test_terminal_recovery_target_uses_map_xy_order",
}


class R4TerminalRuntimeVerificationError(RuntimeError):
    pass


def _load_test_case(project_root: Path) -> type[unittest.TestCase]:
    root_text = str(project_root)
    if root_text not in sys.path:
        sys.path.insert(0, root_text)
    test_path = project_root / TEST_PATH
    spec = importlib.util.spec_from_file_location(
        "test_terminal_runtime_projection",
        test_path,
    )
    if spec is None or spec.loader is None:
        raise R4TerminalRuntimeVerificationError(
            f"Cannot load registered test module: {test_path}"
        )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.TerminalRuntimeProjectionTest


def verify(project_root: Path) -> dict:
    protocol = json.loads(
        (project_root / PROTOCOL_PATH).read_text(encoding="utf-8")
    )
    scenario_ids = {
        scenario.get("id") for scenario in protocol.get("scenarios", [])
    }
    if not (
        protocol.get("protocol_id") == PROTOCOL_ID
        and protocol.get("status") == "precommitted"
        and protocol.get("confirmed_by") == "ShuangYi"
        and scenario_ids == {"S", "U1", "U2", "U3"}
    ):
        raise R4TerminalRuntimeVerificationError(
            "R4 runtime protocol identity or matrix changed"
        )
    test_case = _load_test_case(project_root)
    discovered = {
        name for name in dir(test_case) if name.startswith("test_")
    }
    if discovered != EXPECTED_TESTS:
        raise R4TerminalRuntimeVerificationError(
            f"Registered test set changed: {sorted(discovered)}"
        )
    stream = io.StringIO()
    result = unittest.TextTestRunner(
        stream=stream,
        verbosity=2,
    ).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(test_case)
    )
    if not result.wasSuccessful() or result.testsRun != len(EXPECTED_TESTS):
        raise R4TerminalRuntimeVerificationError(stream.getvalue())
    return {
        "protocol_id": PROTOCOL_ID,
        "status": "accepted",
        "scenario_count": 4,
        "assertion_test_count": result.testsRun,
        "unauthorized_provider_calls": 0,
        "synthetic_waypoint_count": 0,
        "verification_request_count": 1,
        "unsupported_dispositions": [
            "deferred",
            "deferred",
            "rejected",
        ],
        "exhausted_success": 0,
        "exhausted_terminal_reason": (
            "terminal_evidence_budget_exhausted"
        ),
        "navigate_mode": "shadow",
        "proposal_replay_idempotent": True,
    }


def main() -> None:
    project_root = Path(__file__).resolve().parent.parent
    print(json.dumps(verify(project_root), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
