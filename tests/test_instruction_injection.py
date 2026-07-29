import json
from pathlib import Path
import tempfile
import unittest

from vlnce_baselines.injection.instruction_injection import (
    InstructionInjection,
    apply_instruction_injection,
    load_instruction_injections,
)


ORIGINAL = (
    "Leave the sauna and enter the pool room. Stand on the platform at the "
    "end of the pool near the lounge chairs. "
)
MODIFIED = ORIGINAL.replace("lounge chairs", "red sofa")


class InstructionInjectionTest(unittest.TestCase):
    def setUp(self):
        self.injection = InstructionInjection(
            injection_id="episode-312-incorrect-landmark-v1",
            episode_id="312",
            mismatch_type="incorrect_landmark",
            original_instruction=ORIGINAL,
            modified_instruction=MODIFIED,
            original_landmark="lounge chairs",
            injected_landmark="red sofa",
        )

    def test_unconfigured_episode_preserves_instruction(self):
        result = apply_instruction_injection(ORIGINAL, "187", [self.injection])

        self.assertFalse(result.applied)
        self.assertEqual(result.original_instruction, ORIGINAL)
        self.assertEqual(result.effective_instruction, ORIGINAL)
        self.assertIsNone(result.injection)

    def test_configured_episode_applies_instruction_and_trace_metadata(self):
        result = apply_instruction_injection(ORIGINAL, "312", [self.injection])

        self.assertTrue(result.applied)
        self.assertEqual(result.effective_instruction, MODIFIED)
        self.assertEqual(
            result.trace_metadata()["injection"]["mismatch_type"],
            "incorrect_landmark",
        )

    def test_stale_original_instruction_fails_loudly(self):
        with self.assertRaisesRegex(ValueError, "expected a different original"):
            apply_instruction_injection("Different instruction", "312", [self.injection])

    def test_multiple_enabled_injections_for_episode_fail_loudly(self):
        duplicate = InstructionInjection(
            injection_id="duplicate",
            episode_id="312",
            mismatch_type="incorrect_landmark",
            original_instruction=ORIGINAL,
            modified_instruction="Another instruction",
            original_landmark="lounge chairs",
            injected_landmark="another landmark",
        )

        with self.assertRaisesRegex(ValueError, "Multiple enabled"):
            apply_instruction_injection(
                ORIGINAL,
                "312",
                [self.injection, duplicate],
            )

    def test_load_instruction_injections(self):
        payload = {
            "schema_version": 1,
            "injections": [
                {
                    "injection_id": self.injection.injection_id,
                    "episode_id": self.injection.episode_id,
                    "mismatch_type": self.injection.mismatch_type,
                    "original_instruction": ORIGINAL,
                    "modified_instruction": MODIFIED,
                    "original_landmark": "lounge chairs",
                    "injected_landmark": "red sofa",
                    "enabled": True,
                }
            ],
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "injection.json"
            path.write_text(json.dumps(payload), encoding="utf-8")

            loaded = load_instruction_injections(str(path))

        self.assertEqual(loaded, [self.injection])

    def test_repository_episode_312_config(self):
        config_path = (
            Path(__file__).resolve().parents[1]
            / "injection_configs"
            / "episode_312_incorrect_landmark.json"
        )

        loaded = load_instruction_injections(str(config_path))
        result = apply_instruction_injection(ORIGINAL, "312", loaded)

        self.assertTrue(result.applied)
        self.assertEqual(result.effective_instruction, MODIFIED)


if __name__ == "__main__":
    unittest.main()
