import tempfile
import unittest
from pathlib import Path

from eval_scripts.run_exp072 import (
    atomic_visual_gates,
    architecture_gates,
    belief_ask_gates,
    conditional_vision_delivery_gates,
    geometry_neutrality_gates,
    load_protocol,
    operational_retry_eligible,
    plan,
    terminal_conflict_veto_gates,
    verdict,
)


class Exp072RunnerTest(unittest.TestCase):
    @staticmethod
    def belief_items(*, ready):
        supported = {
            "route_landmark_expected",
            "observation_frontier_grounded",
        }
        if ready:
            supported |= {
                "bounded_visual_verification_complete",
                "expected_landmark_mismatch",
                "action_relevant_ambiguity",
            }
        items = []
        for name in (
            "route_landmark_expected",
            "observation_frontier_grounded",
            "bounded_visual_verification_complete",
            "expected_landmark_mismatch",
            "action_relevant_ambiguity",
            "autonomous_discriminator_available",
        ):
            if name in supported:
                assessment = "supported"
            elif name == "autonomous_discriminator_available" or not ready:
                assessment = "contradicted"
            else:
                assessment = "inconclusive"
            items.append({
                "belief_type": name,
                "assessment": assessment,
                "supporting_evidence_ids": (
                    [f"evidence:{name}"] if assessment == "supported" else []
                ),
                "conflicting_evidence_ids": (
                    [f"evidence:{name}"]
                    if assessment == "contradicted" else []
                ),
            })
        return items

    def test_belief_gate_requires_registered_ask_and_raw_lifecycle(self):
        events = [
            {
                "event": "landmark_belief_snapshot_committed",
                "ask_ready": True,
                "belief_set": {
                    "objective_id": "objective:7:0",
                    "route_version": 0,
                    "spatial_revision": 0,
                    "beliefs": self.belief_items(ready=True),
                },
            },
            {
                "event": "evidence_item_recorded",
                "evidence_item": {
                    "producer": "landmark_belief_assessor",
                    "observation": {
                        "beliefs": self.belief_items(ready=True)
                    },
                    "provenance": {
                        "atomic_evidence_ids": ["context", "negative"],
                        "negative_visual_evidence_ids": ["negative"],
                    },
                },
            },
            {
                "event": "dialogue_help_requested",
                "trigger": "belief_gate",
            },
        ]
        raw = {
            "answer_confirmed": True,
            "objective_replaced": True,
            "route_invalidated": True,
            "canonical_state_committed": True,
            "ordered_accumulated_lifecycle": True,
            "canonical_action_transaction_closed": True,
            "post_replacement_objective_bound": True,
            "stop_v2_terminal_disposition": True,
            "stop_v2_exactly_one_terminal_command": True,
        }
        gates, diagnostics = belief_ask_gates(
            events,
            {"required_lifecycle_complete": True},
            expected_ask=True,
            raw_lifecycle_gates=raw,
        )
        self.assertTrue(all(gates.values()))
        self.assertEqual(diagnostics["belief_questions"], 1)

        raw["objective_replaced"] = False
        gates, _ = belief_ask_gates(
            events, {}, expected_ask=True, raw_lifecycle_gates=raw
        )
        self.assertFalse(gates["belief_required_lifecycle_complete"])
        self.assertFalse(gates["belief_objective_replaced"])

    def test_belief_gate_withholds_ask_for_observed_unit(self):
        events = [{
            "event": "landmark_belief_snapshot_committed",
            "ask_ready": False,
            "belief_set": {
                "objective_id": "objective:7:0",
                "route_version": 0,
                "spatial_revision": 0,
                "beliefs": self.belief_items(ready=False),
            },
        }]
        gates, _ = belief_ask_gates(events, {}, expected_ask=False)
        self.assertTrue(all(gates.values()))

    def test_conditional_belief_gate_allows_no_opportunity_without_ask(self):
        gates, diagnostics = belief_ask_gates(
            [], {}, expected_ask=None
        )
        self.assertTrue(all(gates.values()))
        self.assertEqual(diagnostics["expected_ask"], "belief_conditional")
        self.assertFalse(diagnostics["should_ask"])

    def test_conditional_belief_gate_requires_ask_when_ready(self):
        events = [
            {
                "event": "landmark_belief_snapshot_committed",
                "ask_ready": True,
                "belief_set": {
                    "objective_id": "objective:7:0",
                    "route_version": 0,
                    "spatial_revision": 0,
                    "beliefs": self.belief_items(ready=True),
                },
            },
        ]
        gates, diagnostics = belief_ask_gates(
            events, {}, expected_ask=None
        )
        self.assertFalse(gates["belief_ask_matches_registered_unit"])
        self.assertFalse(gates["belief_aggregate_exactly_once"])
        self.assertTrue(diagnostics["should_ask"])

    def test_atomic_visual_gate_requires_determinate_bounded_route_safe_events(self):
        events = [
            {
                "event": "atomic_landmark_observation",
                "visibility": "unknown",
                "unknown_reason": "not_testable",
                "objective_id": "objective:1",
                "route_version": 1,
                "position_bucket": [10, 20],
                "frontier_ready": True,
            },
            {
                "event": "visual_reobservation_requested",
                "request": {"kind": "local_next_best_view"},
            },
            {
                "event": "atomic_landmark_observation",
                "visibility": "not_observed",
                "unknown_reason": None,
                "objective_id": "objective:1",
                "route_version": 1,
                "position_bucket": [11, 20],
                "frontier_ready": True,
            },
            {
                "event": "coupled_visual_hint_ignored",
                "producer": "language_action",
            },
        ]
        gates, diagnostics = atomic_visual_gates(
            events, {"existing": True}, None
        )
        self.assertTrue(all(gates.values()))
        self.assertEqual(diagnostics["atomic_visual_position_counts"], {
            "objective:1": 2
        })

        events[-2]["route_version"] = 2
        gates, _ = atomic_visual_gates(events, {}, None)
        self.assertFalse(gates["atomic_visual_route_preserved"])

    def test_atomic_visual_exhaustion_forbids_later_search_decisions(self):
        events = [
            {
                "event": "atomic_landmark_observation",
                "visibility": "not_observed",
                "objective_id": "objective:1",
                "route_version": 0,
                "position_bucket": [10, 20],
                "frontier_ready": True,
            },
            {
                "event": "visual_reobservation_requested",
                "request": {"kind": "exhausted"},
            },
            {"event": "language_action_decision"},
            {"event": "bounded_visual_search_terminated"},
            {"event": "coupled_visual_hint_ignored"},
        ]
        gates, _ = atomic_visual_gates(events, {}, None)
        self.assertFalse(gates["atomic_visual_exhaustion_closes_search"])

        events.pop(2)
        gates, diagnostics = atomic_visual_gates(events, {}, None)
        self.assertTrue(gates["atomic_visual_exhaustion_closes_search"])
        self.assertEqual(diagnostics["atomic_visual_exhaustions"], 1)
        self.assertEqual(
            diagnostics["atomic_visual_exhaustion_terminations"], 1
        )

    def test_retry_is_limited_to_registered_api_gpu_incomplete_failure(self):
        protocol = {
            "technical_retry": {
                "eligible_log_markers": ["Download multimodal file timed out"]
            }
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "logs").mkdir()
            console = root / "logs/console.log"
            console.write_text("TypeError: immutable state", encoding="utf-8")
            self.assertFalse(operational_retry_eligible(protocol, root))
            console.write_text(
                "Download multimodal file timed out", encoding="utf-8"
            )
            self.assertTrue(operational_retry_eligible(protocol, root))
            (root / "traces").mkdir()
            (root / "traces/episode_trace.jsonl").write_text(
                '{"event":"episode_end"}\n', encoding="utf-8"
            )
            self.assertFalse(operational_retry_eligible(protocol, root))

    def test_plan_locks_new_ids_for_three_frozen_units(self):
        items = plan(load_protocol())
        self.assertEqual(
            [(item["replicate"], item["episode_id"]) for item in items],
            [(1, "454"), (2, "643"), (2, "1148")],
        )
        self.assertTrue(all(item["run_id"].startswith("exp072-") for item in items))

    def test_architecture_gate_requires_bound_post_replacement_outcome(self):
        lifecycle_names = (
            "landmark_mismatch_opportunity",
            "landmark_mismatch_recovery_activated",
            "dialogue_help_requested",
            "dialogue_facts_updated",
            "confirmed_instruction_patch_applied",
            "stale_route_state_invalidated",
        )
        events = [{"event": name, "step": 20} for name in lifecycle_names]
        events[3]["fact_status"] = "confirmed"
        events[4].update(
            {
                "previous_objective_id": "objective:old",
                "objective_id": "objective:new",
                "route_version": 2,
            }
        )
        events[5].update({"objective_id": "objective:new", "route_version": 2})
        events.extend(
            [
                {
                    "event": "canonical_task_state_committed",
                    "step": 20,
                    "objective_id": "objective:new",
                    "route_version": 2,
                },
                {
                    "event": "episode_end",
                    "step": 30,
                },
                {
                    "event": "canonical_action_outcome_recorded",
                    "step": 21,
                    "command": {
                        "command_id": "command:1",
                        "objective_id": "objective:new",
                        "route_version": 2,
                        "expected_outcome": "translation_or_blockage_observed",
                    },
                    "outcome": {
                        "command_id": "command:1",
                        "objective_id": "objective:new",
                        "route_version": 2,
                        "expected_outcome": "translation_or_blockage_observed",
                    },
                },
            ]
        )
        events.insert(
            4,
            {
                "event": "canonical_action_outcome_recorded",
                "step": 20,
                "command": {
                    "command_id": "command:pre-patch",
                    "objective_id": "objective:old",
                    "route_version": 1,
                    "expected_outcome": "heading_change_observed",
                },
                "outcome": {
                    "command_id": "command:pre-patch",
                    "objective_id": "objective:old",
                    "route_version": 1,
                    "expected_outcome": "heading_change_observed",
                },
            },
        )
        treatment = {"contract_valid": True, "treatment_delivered": True}
        self.assertTrue(all(architecture_gates(events, treatment).values()))
        events[-1]["outcome"]["objective_id"] = "objective:old"
        self.assertFalse(
            architecture_gates(events, treatment)[
                "canonical_action_transaction_closed"
            ]
        )

    def test_accumulated_evidence_allows_ordered_delayed_lifecycle(self):
        names = (
            "landmark_mismatch_opportunity",
            "landmark_mismatch_recovery_activated",
            "dialogue_help_requested",
            "confirmed_instruction_patch_applied",
            "dialogue_facts_updated",
            "stale_route_state_invalidated",
        )
        events = [
            {"event": name, "step": 10 + index}
            for index, name in enumerate(names)
        ]
        events[4]["fact_status"] = "confirmed"
        events[3].update({
            "previous_objective_id": "objective:old",
            "objective_id": "objective:new",
            "route_version": 2,
        })
        events[5].update({
            "objective_id": "objective:new",
            "route_version": 2,
        })
        events.extend([
            {
                "event": "canonical_task_state_committed",
                "step": 17,
                "objective_id": "objective:new",
                "route_version": 2,
            },
            {
                "event": "canonical_action_outcome_recorded",
                "step": 18,
                "command": {
                    "command_id": "command:1",
                    "objective_id": "objective:new",
                    "route_version": 2,
                    "expected_outcome": "translation_or_blockage_observed",
                },
                "outcome": {
                    "command_id": "command:1",
                    "objective_id": "objective:new",
                    "route_version": 2,
                    "expected_outcome": "translation_or_blockage_observed",
                },
            },
            {"event": "episode_end", "step": 30},
        ])

        gates = architecture_gates(
            events,
            {"contract_valid": True, "treatment_delivered": True},
            accumulated_evidence=True,
        )

        self.assertNotIn("immediate_lifecycle", gates)
        self.assertTrue(gates["ordered_accumulated_lifecycle"])
        self.assertTrue(gates["canonical_state_committed"])

    def test_verdict_requires_all_gates_and_two_successes(self):
        def record(success):
            return {"gates": {"contract": True}, "metrics": {"success": success}}

        self.assertEqual(verdict([record(1)], 3, 2), "partial")
        self.assertEqual(
            verdict([record(1), record(1), record(0)], 3, 2),
            "level1_passed",
        )
        self.assertEqual(
            verdict([record(1), record(0), record(0)], 3, 2),
            "limited_existence",
        )
        self.assertEqual(
            verdict(
                [record(0), record(0), record(0)], 3, 2,
                "vision_source_availability",
            ),
            "level1_passed",
        )

    def test_conditional_delivery_requires_vision_but_not_ask_without_quorum(self):
        raw = {
            "operational_complete": True,
            "authority_safe": True,
            "required_lifecycle_complete": False,
            "answer_confirmed": False,
            "objective_replaced": False,
            "route_invalidated": False,
            "canonical_state_committed": False,
            "ordered_accumulated_lifecycle": False,
            "canonical_action_transaction_closed": False,
            "post_replacement_objective_bound": False,
            "stop_v2_bounded_attempts": False,
            "stop_v2_terminal_disposition": False,
            "stop_v2_exactly_one_terminal_command": False,
            "stop_v2_correction_audited": False,
        }
        events = [{
            "event": "vision_landmark_observation_quality",
            "visibility": "not_observed",
            "unknown_reason": None,
            "determinate": True,
        }]

        gates, diagnostics = conditional_vision_delivery_gates(events, raw)

        self.assertTrue(all(gates.values()))
        self.assertFalse(diagnostics["lifecycle_required"])
        self.assertFalse(
            diagnostics["raw_lifecycle_gates"]["required_lifecycle_complete"]
        )

    def test_atomic_mode_does_not_require_retired_coupled_vision_events(self):
        gates, _ = conditional_vision_delivery_gates(
            [], {"required_lifecycle_complete": False},
            require_legacy_vision=False,
        )
        self.assertTrue(gates["vision_quality_classified"])
        self.assertTrue(gates["vision_source_determinate"])

    def test_conditional_delivery_keeps_lifecycle_required_after_quorum(self):
        events = [
            {
                "event": "vision_landmark_observation_quality",
                "visibility": "unknown",
                "unknown_reason": "ambiguous",
                "determinate": False,
            },
            {"event": "landmark_observation", "negative_quorum_met": True},
        ]
        gates, diagnostics = conditional_vision_delivery_gates(
            events, {"required_lifecycle_complete": False}
        )

        self.assertTrue(diagnostics["lifecycle_required"])
        self.assertFalse(gates["required_lifecycle_complete"])
        self.assertFalse(gates["vision_source_determinate"])

    def test_stop_v2_gates_require_bounded_disposition_and_one_stop(self):
        events = [
            {
                "event": "enforced_gate_disposition",
                "candidate_action": "STOP",
                "execution": {"disposition": "deferred"},
            },
            {"event": "terminal_directed_correction_requested"},
            {
                "event": "enforced_gate_disposition",
                "candidate_action": "STOP",
                "execution": {"disposition": "executed"},
            },
            {
                "event": "stop_action_queued",
                "final_disposition": "evidence_supported",
            },
            {
                "event": "canonical_action_outcome_recorded",
                "command": {"expected_outcome": "episode_terminal"},
            },
        ]
        gates = architecture_gates(
            events,
            {"contract_valid": True, "treatment_delivered": True},
            stop_v2=True,
        )
        self.assertTrue(gates["stop_v2_bounded_attempts"])
        self.assertTrue(gates["stop_v2_terminal_disposition"])
        self.assertTrue(gates["stop_v2_exactly_one_terminal_command"])
        self.assertTrue(gates["stop_v2_correction_audited"])

        events.insert(1, events[0].copy())
        events.insert(1, events[0].copy())
        gates = architecture_gates(
            events,
            {"contract_valid": True, "treatment_delivered": True},
            stop_v2=True,
        )
        self.assertFalse(gates["stop_v2_bounded_attempts"])

    def test_terminal_conflict_veto_gate_rejects_executed_stop(self):
        events = [
            {
                "event": "terminal_evidence_recorded",
                "step": 12,
                "aggregate_relation": "conflicts",
            },
            {
                "event": "evidence_envelope_observed",
                "step": 12,
                "envelope": {
                    "proposal": {"action": "STOP"},
                    "execution": {"disposition": "executed"},
                },
            },
        ]
        gates, diagnostics = terminal_conflict_veto_gates(events, {})
        self.assertFalse(gates["terminal_conflict_never_authorizes_stop"])
        self.assertEqual(diagnostics["terminal_conflict_steps"], [12])
        self.assertEqual(diagnostics["terminal_conflict_stop_violations"], 1)

        events[1]["envelope"]["execution"]["disposition"] = "deferred"
        gates, diagnostics = terminal_conflict_veto_gates(events, {})
        self.assertTrue(gates["terminal_conflict_never_authorizes_stop"])
        self.assertEqual(diagnostics["terminal_conflict_stop_violations"], 0)

    def test_geometry_neutrality_gate_rejects_stale_conflict_semantics(self):
        neutral = [{
            "event": "terminal_stop_deferred",
            "evidence_newness_basis": [
                "persistent_footprint_traversability_unresolved"
            ],
        }]
        gates, diagnostics = geometry_neutrality_gates(neutral, {}, True)
        self.assertTrue(gates["geometry_missing_intersection_is_neutral"])
        self.assertEqual(diagnostics["geometry_neutral_traversability_events"], 1)

        gates, diagnostics = geometry_neutrality_gates([], {}, True)
        self.assertTrue(gates["geometry_missing_intersection_is_neutral"])
        self.assertEqual(diagnostics["geometry_neutral_traversability_events"], 0)

        stale = [{
            "event": "terminal_stop_deferred",
            "evidence_newness_basis": [
                "persistent_footprint_has_no_traversable_cell"
            ],
        }]
        gates, diagnostics = geometry_neutrality_gates(stale, {}, False)
        self.assertFalse(gates["geometry_missing_intersection_is_neutral"])
        self.assertEqual(diagnostics["geometry_stale_traversability_conflicts"], 1)


if __name__ == "__main__":
    unittest.main()
