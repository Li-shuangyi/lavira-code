import unittest

from vlnce_baselines.evidence.contracts import (
    DecisionGateResult,
    DecisionKind,
    GateDecision,
    GateMode,
    SupportStatus,
)
from vlnce_baselines.evidence.envelope_builder import (
    ObserveOnlyEnvelopeBuilder,
    load_run_identity,
)
from vlnce_baselines.lavira_main import LaViRA
from pathlib import Path
import json
import tempfile


class EvidenceEnvelopeTest(unittest.TestCase):
    def setUp(self):
        self.builder = ObserveOnlyEnvelopeBuilder(
            run_id="run-001",
            experiment_id="EXP-TEST",
        )

    def test_language_decision_is_preserved_by_identity(self):
        decision = {
            "action": "NAVIGATE",
            "direction": "left",
            "reasoning": "pool is visible",
        }

        observed, envelope = self.builder.observe(
            decision=decision,
            decision_kind=DecisionKind.LANGUAGE_ACTION,
            episode_id="312",
            step=157,
            belief_id="belief:312:157",
        )

        self.assertIs(observed, decision)
        self.assertEqual(envelope.proposal.action, "NAVIGATE")
        self.assertEqual(envelope.proposal.parameters, {"direction": "left"})
        self.assertEqual(envelope.gate_result.mode, GateMode.OBSERVE_ONLY)
        self.assertEqual(envelope.gate_result.decision, GateDecision.ALLOW)

    def test_vision_decision_uses_typed_target_parameters(self):
        decision = {
            "action": "STOP",
            "target": "platform near lounge chairs",
            "x": 100,
            "y": 200,
        }

        observed, envelope = self.builder.observe(
            decision=decision,
            decision_kind=DecisionKind.VISION_ACTION,
            episode_id="312",
            step=212,
            belief_id="belief:312:212",
        )

        self.assertIs(observed, decision)
        self.assertEqual(envelope.proposal.action, "STOP")
        self.assertEqual(
            envelope.proposal.parameters["target"],
            "platform near lounge chairs",
        )

    def test_observe_only_gate_cannot_select_another_action(self):
        with self.assertRaisesRegex(ValueError, "preserve the action"):
            DecisionGateResult(
                proposal_id="proposal-1",
                mode=GateMode.OBSERVE_ONLY,
                decision=GateDecision.SUSPICIOUS,
                support_status=SupportStatus.CONFLICTING,
                reason_codes=(),
                missing_evidence=(),
                conflicting_evidence_ids=(),
            )

    def test_run_identity_comes_from_manifest(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir) / "runs" / "run-001"
            trace_dir = run_dir / "traces"
            trace_dir.mkdir(parents=True)
            (run_dir / "manifest.json").write_text(
                json.dumps(
                    {
                        "run_id": "run-001",
                        "experiment_id": "EXP-009",
                    }
                ),
                encoding="utf-8",
            )

            identity = load_run_identity(
                str(trace_dir / "episode_trace.jsonl")
            )

        self.assertEqual(identity, ("run-001", "EXP-009"))

    def test_lavira_boundary_emits_envelope_without_mutating_decision(self):
        trainer = LaViRA.__new__(LaViRA)
        trainer.current_episode_id = "312"
        trainer.current_step = 157
        trainer.evidence_envelope_builder = self.builder
        trace_events = []
        trainer._trace = lambda event, **payload: trace_events.append(
            (event, payload)
        )
        decision = {"action": "NAVIGATE", "direction": "left"}

        observed = trainer._observe_high_level_decision(
            decision,
            DecisionKind.LANGUAGE_ACTION,
        )

        self.assertIs(observed, decision)
        self.assertEqual(trace_events[0][0], "evidence_envelope_observed")
        envelope = trace_events[0][1]["envelope"]
        self.assertEqual(envelope["gate_result"]["mode"], "observe_only")
        self.assertEqual(envelope["gate_result"]["decision"], "allow")


if __name__ == "__main__":
    unittest.main()
