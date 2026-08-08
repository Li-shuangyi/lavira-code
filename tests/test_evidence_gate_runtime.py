import unittest

from vlnce_baselines.evidence.landmark_conflict_assessor import (
    LandmarkConflictAssessor,
)

from vlnce_baselines.evidence.selective_enforcement import (
    InstructionMismatchSelectiveDecisionGate,
)
from vlnce_baselines.evidence.shadow_decision_gate import (
    InstructionMismatchShadowDecisionGate,
)
from vlnce_baselines.workflows.evidence_gate_runtime import (
    build_evidence_gate_runtime,
)


def build(mode, *, continuity=False):
    return build_evidence_gate_runtime(
        mode=mode,
        terminal_continuity_enabled=continuity,
        policy_id="r3-shadow",
        policy_version="1.1.0",
        terminal_continuity_policy_id="r4-continuity",
        terminal_continuity_policy_version="3.0.0-alpha.1",
        terminal_max_verifications=1,
        terminal_max_deferrals=2,
    )


class EvidenceGateRuntimeTest(unittest.TestCase):
    def test_runtime_uses_registered_conflict_thresholds(self):
        assessor = LandmarkConflictAssessor(1, 1, 1)
        runtime = build_evidence_gate_runtime(
            mode="terminal_enforced",
            terminal_continuity_enabled=False,
            policy_id="r3-shadow",
            policy_version="1.1.0",
            terminal_continuity_policy_id="r4-continuity",
            terminal_continuity_policy_version="3.0.0-alpha.1",
            terminal_max_verifications=1,
            terminal_max_deferrals=2,
            conflict_assessor=assessor,
        )

        self.assertIs(runtime.gate_policy.shadow_policy.conflict_assessor, assessor)

    def test_four_modes_have_nonoverlapping_terminal_authority(self):
        observe = build("observe_only")
        shadow = build("shadow")
        selective = build("selective_enforced")
        terminal = build("terminal_enforced")

        self.assertIsNone(observe.gate_policy)
        self.assertIsNone(observe.terminal_stop_workflow)
        self.assertIsInstance(
            shadow.gate_policy,
            InstructionMismatchShadowDecisionGate,
        )
        self.assertIsNone(shadow.terminal_stop_workflow)
        self.assertIsInstance(
            selective.gate_policy,
            InstructionMismatchSelectiveDecisionGate,
        )
        self.assertIsNone(selective.terminal_stop_workflow)
        self.assertIsInstance(
            terminal.gate_policy,
            InstructionMismatchSelectiveDecisionGate,
        )
        self.assertIsNotNone(terminal.terminal_stop_workflow)

    def test_terminal_continuity_remains_shadow_only(self):
        runtime = build("shadow", continuity=True)
        self.assertEqual(runtime.gate_policy.policy_id, "r4-continuity")

        with self.assertRaises(ValueError):
            build("terminal_enforced", continuity=True)

    def test_unknown_mode_fails_loudly(self):
        with self.assertRaises(ValueError):
            build("terminal-ish")


if __name__ == "__main__":
    unittest.main()
