import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from eval_scripts.aggregate_exp177 import replay_audit
from eval_scripts.run_exp177 import load_protocol


class Exp177ReplayedNbvBudgetProbeTest(unittest.TestCase):
    def test_protocol_freezes_pre_atomic_boundary(self):
        contract = load_protocol()["replay_contract"]
        self.assertEqual(contract["decision_count"], 26)
        self.assertEqual(contract["first_live_step"], 293)

    def test_replay_audit_requires_live_atomic_opportunity(self):
        protocol = load_protocol()
        contract = protocol["replay_contract"]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            prefix = root / "prefix.jsonl"
            prefix.write_text("frozen\n")
            contract["prefix_path"] = str(prefix)
            contract["prefix_sha256"] = hashlib.sha256(prefix.read_bytes()).hexdigest()
            events = [
                {
                    "event": "language_action_decision",
                    "step": index,
                    "decision": {"_decision_replay": {"index": index}},
                }
                for index in range(26)
            ] + [
                {
                    "event": "vision_action_decision",
                    "step": 294,
                    "bbox": {"_decision_replay": {"index": 25}},
                },
                {"event": "language_action_decision", "step": 293, "decision": {}},
                {"event": "atomic_landmark_observation"},
                {"event": "visual_reobservation_navigation_dispatched"},
            ]
            trace = root / "traces/episode_trace.jsonl"
            trace.parent.mkdir()
            trace.write_text("".join(json.dumps(event) + "\n" for event in events))
            audit = replay_audit(root, protocol)
        self.assertTrue(audit["valid"])
        self.assertEqual(audit["replay_events"], 27)
        self.assertEqual(audit["replayed_decisions"], 26)

    def test_replay_without_atomic_opportunity_fails(self):
        protocol = load_protocol()
        contract = protocol["replay_contract"]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            prefix = root / "prefix.jsonl"
            prefix.write_text("frozen\n")
            contract["prefix_path"] = str(prefix)
            contract["prefix_sha256"] = hashlib.sha256(prefix.read_bytes()).hexdigest()
            events = [
                {
                    "event": "vision_action_decision",
                    "step": index,
                    "bbox": {"_decision_replay": {"index": index}},
                }
                for index in range(26)
            ] + [
                {"event": "language_action_decision", "step": 293, "decision": {}},
                {"event": "episode_end"},
            ]
            trace = root / "traces/episode_trace.jsonl"
            trace.parent.mkdir()
            trace.write_text("".join(json.dumps(event) + "\n" for event in events))
            audit = replay_audit(root, protocol)
        self.assertFalse(audit["valid"])


if __name__ == "__main__":
    unittest.main()
