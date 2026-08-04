import unittest

from eval_scripts.aggregate_exp039 import summarize


def protocol():
    return {
        "protocol_id": "EXP-039",
        "resource_envelope": {"runs": 2},
        "maximum_claim": "bounded claim",
    }


def records():
    return [
        {
            "run_id": f"run-{replicate}",
            "replicate": replicate,
            "episode_id": "670",
            "metrics": {"success": success},
            "treatment": {"contract_valid": True, "authority_violations": 0},
        }
        for replicate, success in ((1, 1), (2, 0))
    ]


class AggregateExp039Test(unittest.TestCase):
    def test_operational_completion_cannot_mask_failed_delivery_gate(self):
        summary = summarize(
            protocol(), records(), {},
            {"status": "failed", "contract_hash": "hash"},
        )
        self.assertEqual(summary["status"], "operationally_complete_treatment_invalid")
        self.assertFalse(summary["treatment_valid"])
        self.assertIsNone(summary["paired_mechanism_vs_frozen_injected"])

    def test_effectiveness_is_computed_only_after_all_gates_pass(self):
        injected = {
            (1, "670"): {"metrics": {"success": 0}},
            (2, "670"): {"metrics": {"success": 0}},
        }
        summary = summarize(
            protocol(), records(), injected,
            {"status": "passed", "contract_hash": "hash"},
        )
        self.assertEqual(summary["status"], "operationally_complete_treatment_valid")
        self.assertEqual(
            summary["paired_mechanism_vs_frozen_injected"],
            {"wins": 1, "losses": 0, "ties": 1},
        )


if __name__ == "__main__":
    unittest.main()
