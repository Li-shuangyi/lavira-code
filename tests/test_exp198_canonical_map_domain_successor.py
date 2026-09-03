import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from eval_scripts.aggregate_exp198 import map_domain_audit
from eval_scripts.run_exp198 import load_protocol


class Exp198CanonicalMapDomainSuccessorTest(unittest.TestCase):
    def test_protocol_restores_confirmed_48m_map_for_current_chain(self):
        protocol = load_protocol()
        self.assertEqual(protocol["protocol_id"], "EXP-198")
        self.assertEqual(protocol["runtime_overrides"], {"MAP.MAP_SIZE_CM": 4800})
        self.assertEqual(protocol["replay_contract"]["decision_count"], 10)

    def test_domain_audit_requires_centered_map_depth_and_footprint(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            trace = root / "traces/episode_trace.jsonl"
            trace.parent.mkdir(parents=True)
            events = [
                {"event": "step_state", "agent_map": [480, 480]},
                {"event": "terminal_evidence_recorded", "depth_sample_count": 20},
                {"event": "terminal_occupancy_context", "persistent_footprint_cell_count": 12},
            ]
            trace.write_text("".join(json.dumps(event) + "\n" for event in events))
            self.assertTrue(map_domain_audit(root, load_protocol())["valid"])

    def test_domain_audit_rejects_old_24m_center(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            trace = root / "traces/episode_trace.jsonl"
            trace.parent.mkdir(parents=True)
            events = [
                {"event": "step_state", "agent_map": [240, 240]},
                {"event": "terminal_evidence_recorded", "depth_sample_count": 20},
                {"event": "terminal_occupancy_context", "persistent_footprint_cell_count": 12},
            ]
            trace.write_text("".join(json.dumps(event) + "\n" for event in events))
            self.assertFalse(map_domain_audit(root, load_protocol())["valid"])


if __name__ == "__main__":
    unittest.main()
