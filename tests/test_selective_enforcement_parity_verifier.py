import copy
from pathlib import Path
import unittest

from eval_scripts.verify_behavioral_baseline import load_jsonl
from eval_scripts.verify_selective_enforcement_parity import (
    SelectiveEnforcementParityError,
    verify_trace_contract,
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SOURCE_TRACE = (
    PROJECT_ROOT
    / "artifacts"
    / "runs"
    / "reconstruction-r2-recovery-boundary-03"
    / "traces"
    / "episode_trace.jsonl"
)


class SelectiveEnforcementParityVerifierTest(unittest.TestCase):
    def setUp(self):
        if not SOURCE_TRACE.is_file():
            self.skipTest("Frozen Run-03 trace is unavailable")
        self.source_records = load_jsonl(SOURCE_TRACE)
        self.candidate_records = copy.deepcopy(self.source_records)
        enforced_events = []
        for record in self.candidate_records:
            if record.get("event") != "evidence_envelope_finalized":
                continue
            envelope = record["envelope"]
            proposal = envelope["proposal"]
            kind = proposal["decision_kind"]
            if kind not in {"recovery_action", "interaction_action"}:
                continue
            gate = envelope["gate_result"]
            gate["mode"] = "enforced"
            gate["recommendation_applied"] = True
            gate["policy_id"] = "instruction_mismatch_selective_gate"
            gate["policy_version"] = "2.0.0"
            envelope["schema_version"] = "2.0.0"
            envelope["execution"] = {
                "proposal_id": proposal["proposal_id"],
                "disposition": "executed",
                "executed_action": {
                    "proposal_id": proposal["proposal_id"],
                    "action": proposal["action"],
                    "parameters": proposal["parameters"],
                    "executor": "lavira_selective_boundary",
                },
                "reason_codes": gate["reason_codes"],
            }
            enforced_events.append(
                {
                    "event": "enforced_gate_disposition",
                    "proposal_id": proposal["proposal_id"],
                    "gate_decision": gate["decision"],
                    "recommendation_applied": True,
                    "execution": envelope["execution"],
                }
            )

        request_index = next(
            index
            for index, record in enumerate(self.candidate_records)
            if record.get("event") == "dialogue_help_requested"
        )
        self.candidate_records[request_index:request_index] = (
            enforced_events
        )

    def test_accepts_registered_mixed_authority_shape(self):
        report = verify_trace_contract(
            records=self.candidate_records,
            representation_records=self.source_records,
        )

        self.assertEqual(
            report["applied_counts"],
            {"recovery_action": 1, "interaction_action": 1},
        )
        self.assertEqual(
            report["exact_la_va_action_identity_count"],
            24,
        )
        self.assertEqual(report["synthetic_movement_count"], 0)

    def test_rejects_la_va_mutation(self):
        finalized = next(
            record["envelope"]
            for record in self.candidate_records
            if record.get("event") == "evidence_envelope_finalized"
            and record["envelope"]["proposal"]["decision_kind"]
            == "language_action"
        )
        finalized["proposal"]["parameters"]["direction"] = "right"

        with self.assertRaisesRegex(
            SelectiveEnforcementParityError,
            "LA/VA action identity",
        ):
            verify_trace_contract(
                records=self.candidate_records,
                representation_records=self.source_records,
            )

    def test_rejects_provider_before_applied_ask(self):
        request = next(
            record
            for record in self.candidate_records
            if record.get("event") == "dialogue_help_requested"
        )
        self.candidate_records.remove(request)
        self.candidate_records.insert(0, request)

        with self.assertRaisesRegex(
            SelectiveEnforcementParityError,
            "before applied Ask",
        ):
            verify_trace_contract(
                records=self.candidate_records,
                representation_records=self.source_records,
            )


if __name__ == "__main__":
    unittest.main()
