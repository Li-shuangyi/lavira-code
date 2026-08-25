import ast
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_ROOT = ROOT / "vlnce_baselines" / "evidence"
INJECTION_ROOT = ROOT / "vlnce_baselines" / "injection"
WORKFLOW_ROOT = ROOT / "vlnce_baselines" / "workflows"
CONTROL_ROOT = ROOT / "vlnce_baselines" / "control"
RUNTIME_PATH = ROOT / "vlnce_baselines" / "lavira_main.py"


def imported_modules(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.append(node.module)
    return tuple(modules)


class FourLayerDependencyTest(unittest.TestCase):
    def test_l0_control_contracts_do_not_import_project_layers(self):
        imports = imported_modules(CONTROL_ROOT / "contracts.py")
        self.assertFalse(
            tuple(
                module
                for module in imports
                if module.startswith("vlnce_baselines")
            )
        )

    def test_l0_contracts_do_not_import_project_layers(self):
        imports = imported_modules(EVIDENCE_ROOT / "contracts.py")

        self.assertFalse(
            tuple(
                module
                for module in imports
                if module.startswith("vlnce_baselines")
            )
        )

    def test_l1_evidence_modules_do_not_import_l2_or_l3(self):
        forbidden_prefixes = (
            "vlnce_baselines.workflows",
            "vlnce_baselines.lavira_main",
            "vlnce_baselines.replay",
        )
        violations = []
        for path in sorted(EVIDENCE_ROOT.glob("*.py")):
            for module in imported_modules(path):
                if module.startswith(forbidden_prefixes):
                    violations.append(
                        f"{path.relative_to(ROOT)} -> {module}"
                    )

        self.assertEqual(violations, [])

    def test_l1_injection_modules_do_not_import_l2_or_l3(self):
        forbidden_prefixes = (
            "vlnce_baselines.workflows",
            "vlnce_baselines.lavira_main",
            "vlnce_baselines.replay",
        )
        violations = []
        for path in sorted(INJECTION_ROOT.glob("*.py")):
            for module in imported_modules(path):
                if module.startswith(forbidden_prefixes):
                    violations.append(
                        f"{path.relative_to(ROOT)} -> {module}"
                    )

        self.assertEqual(violations, [])

    def test_l2_workflows_do_not_import_l3_runtime(self):
        violations = []
        for path in sorted(WORKFLOW_ROOT.glob("*.py")):
            for module in imported_modules(path):
                if module.startswith("vlnce_baselines.lavira_main"):
                    violations.append(
                        f"{path.relative_to(ROOT)} -> {module}"
                    )

        self.assertEqual(violations, [])

    def test_l3_composes_recovery_through_l2_boundary(self):
        source = RUNTIME_PATH.read_text(encoding="utf-8")
        self.assertIn("RecoveryExecutionWorkflow()", source)
        self.assertNotIn("CanonicalTaskStateStore()", source)
        self.assertNotIn("ActionTransactionWorkflow(", source)
        self.assertNotIn("SpatialSemanticsKernel.", source)

    def test_l1_builder_does_not_own_l2_terminal_workflow(self):
        source = (EVIDENCE_ROOT / "envelope_builder.py").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("self.terminal_stop_workflow", source)
        self.assertNotIn("self._terminal_stop_directives", source)

    def test_habitat_action_dispatch_has_one_runtime_owner(self):
        tree = ast.parse(
            RUNTIME_PATH.read_text(encoding="utf-8"),
            filename=str(RUNTIME_PATH),
        )
        owners = []

        class DispatchVisitor(ast.NodeVisitor):
            def __init__(self):
                self.function = None

            def visit_FunctionDef(self, node):
                previous = self.function
                self.function = node.name
                self.generic_visit(node)
                self.function = previous

            def visit_Call(self, node):
                function = node.func
                if (
                    isinstance(function, ast.Attribute)
                    and function.attr == "step"
                    and isinstance(function.value, ast.Attribute)
                    and function.value.attr == "envs"
                    and isinstance(function.value.value, ast.Name)
                    and function.value.value.id == "self"
                ):
                    owners.append(self.function)
                self.generic_visit(node)

        DispatchVisitor().visit(tree)
        self.assertEqual(owners, ["_execute_environment_actions"])

    def test_runtime_navigation_targets_are_committed_to_canonical_state(self):
        source_lines = RUNTIME_PATH.read_text(encoding="utf-8").splitlines()
        assignments = [
            line.strip()
            for line in source_lines
            if "target_map_x, target_map_y =" in line
        ]
        self.assertTrue(assignments)
        self.assertTrue(
            all(
                any(boundary in line for boundary in (
                    "set_navigation_target(",
                    "clear_navigation_target(",
                    "navigation_target()",
                ))
                for line in assignments
            ),
            assignments,
        )

    def test_runtime_has_no_navigation_workflow_shadow_flags(self):
        source = RUNTIME_PATH.read_text(encoding="utf-8")
        for flag in (
            "going_to_stop",
            "panorama_got",
            "navigate_or_not",
            "terminal_translation_cells",
            "terminal_cycle_replan_requested",
        ):
            self.assertNotIn(flag, source)

    def test_route_replacement_resets_terminal_attempt_authority(self):
        source = RUNTIME_PATH.read_text(encoding="utf-8")
        invalidation = source.split(
            "        def invalidate_stale_route_state():", 1
        )[1].split("        # Initial map status", 1)[0]
        self.assertIn("self.terminal_stop_workflow.reset_episode(", invalidation)

    def test_canonical_facade_is_only_mutable_state_owner(self):
        owners = []
        for path in sorted(CONTROL_ROOT.glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and node.attr == "_state":
                    owners.append(path.name)
        self.assertEqual(set(owners), {"task_state.py"})

        reducers = (CONTROL_ROOT / "state_reducers.py").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("self._state", reducers)

    def test_runtime_instruction_has_no_direct_writer(self):
        source_lines = RUNTIME_PATH.read_text(encoding="utf-8").splitlines()
        direct_writes = [
            line.strip()
            for line in source_lines
            if "self.instruction =" in line
        ]
        self.assertEqual(direct_writes, [])

    def test_stop_is_frozen_before_environment_queue(self):
        source = RUNTIME_PATH.read_text(encoding="utf-8")
        self.assertNotIn("action_list.append(0)", source)
        self.assertIn("queued_stop_command = self._prepare_environment_command", source)
        self.assertIn("prepared_command=prepared_command", source)

    def test_runtime_has_no_episode_id_specific_repair(self):
        tree = ast.parse(
            RUNTIME_PATH.read_text(encoding="utf-8"),
            filename=str(RUNTIME_PATH),
        )
        violations = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Compare):
                continue
            if "current_episode_id" not in ast.unparse(node.left):
                continue
            constants = [
                comparator.value
                for comparator in node.comparators
                if isinstance(comparator, ast.Constant)
                and isinstance(comparator.value, (str, int))
                and not isinstance(comparator.value, bool)
            ]
            if constants:
                violations.append((node.lineno, constants))
        self.assertEqual(violations, [])

    def test_visual_projection_uses_canonical_spatial_semantics(self):
        source = RUNTIME_PATH.read_text(encoding="utf-8")
        self.assertIn("task_state_store.pose_to_grid_cell", source)
        self.assertNotIn("int(target[0] * 100.0 / self.resolution)", source)
        self.assertNotIn("int(target[1] * 100.0 / self.resolution)", source)

    def test_runtime_has_no_habitat_goal_oracle(self):
        runtime_source = RUNTIME_PATH.read_text(encoding="utf-8")
        environment_source = (
            ROOT / "vlnce_baselines" / "common" / "environments.py"
        ).read_text(encoding="utf-8")
        self.assertNotIn("oracle_goal_action", runtime_source)
        self.assertNotIn("oracle_goal_action", environment_source)
        self.assertNotIn("ShortestPathFollower", environment_source)


if __name__ == "__main__":
    unittest.main()
