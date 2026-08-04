import ast
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_ROOT = ROOT / "vlnce_baselines" / "evidence"
INJECTION_ROOT = ROOT / "vlnce_baselines" / "injection"
WORKFLOW_ROOT = ROOT / "vlnce_baselines" / "workflows"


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


if __name__ == "__main__":
    unittest.main()
