import unittest

from vlnce_baselines.evidence.terminal_perception_parser import (
    TerminalPerceptionParser,
    canonicalize_terminal_stop_target,
    terminal_stop_payload_contract_error,
    terminal_stop_target_matches_goal_region,
)


class TerminalPerceptionParserTest(unittest.TestCase):
    def test_preflight_reports_contract_error_and_accepts_correction(self):
        stop = {
            "action": "STOP",
            "target": "fire extinguisher",
            "terminal_evidence": self.payload(),
        }
        stop["terminal_evidence"]["landmark_label"] = "fire extinguisher"
        stop["terminal_evidence"]["goal_region_label"] = (
            "floor area in front of the fire extinguisher"
        )

        self.assertEqual(
            terminal_stop_payload_contract_error(
                stop, image_width=640, image_height=480
            ),
            "STOP target must exactly equal "
            "terminal_evidence.goal_region_label",
        )
        original_target = stop["target"]
        stop = canonicalize_terminal_stop_target(stop)
        self.assertEqual(original_target, "fire extinguisher")
        self.assertEqual(
            stop["target"], stop["terminal_evidence"]["goal_region_label"]
        )
        self.assertIsNone(
            terminal_stop_payload_contract_error(
                stop, image_width=640, image_height=480
            )
        )

    def test_stop_target_must_match_declared_goal_region(self):
        stop = {
            "action": "STOP",
            "target": "large tub",
            "terminal_evidence": {
                "goal_region_label": "floor area in front of large tub",
            },
        }

        self.assertFalse(terminal_stop_target_matches_goal_region(stop))
        stop["target"] = "floor area in front of large tub"
        self.assertTrue(terminal_stop_target_matches_goal_region(stop))
        self.assertTrue(
            terminal_stop_target_matches_goal_region(
                {"action": "NAVIGATE", "target": "large tub"}
            )
        )
    def setUp(self):
        self.parser = TerminalPerceptionParser()

    @staticmethod
    def payload():
        return {
            "landmark_label": "lounge chairs",
            "landmark_visible": True,
            "landmark_bbox_2d": [375, 548, 691, 658],
            "goal_region_label": "poolside standing surface",
            "goal_region_visible": True,
            "goal_region_bbox_2d": [0, 610, 1000, 1000],
            "image_alone_proves_agent_in_goal_region": False,
        }

    def test_parses_normalized_contract_and_pixel_region_bbox(self):
        parsed = self.parser.parse(
            payload=self.payload(),
            image_width=640,
            image_height=480,
            source_image_sha256="image-sha256",
        )

        self.assertEqual(
            parsed.visual_observation.goal_region_bbox.to_tuple(),
            (0, 610, 1000, 1000),
        )
        self.assertEqual(
            parsed.goal_region_bbox_pixels,
            (0, 293, 640, 480),
        )

    def test_missing_or_nonboolean_fields_fail_closed(self):
        for key, value in (
            ("goal_region_visible", "yes"),
            ("image_alone_proves_agent_in_goal_region", "false"),
        ):
            payload = self.payload()
            payload[key] = value
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    self.parser.parse(
                        payload=payload,
                        image_width=640,
                        image_height=480,
                        source_image_sha256="image-sha256",
                    )

    def test_out_of_range_terminal_bbox_fails_closed(self):
        payload = self.payload()
        payload["goal_region_bbox_2d"] = [0, 610, 1001, 1000]

        with self.assertRaises(ValueError):
            self.parser.parse(
                payload=payload,
                image_width=640,
                image_height=480,
                source_image_sha256="image-sha256",
            )

    def test_landmark_cannot_be_reused_as_goal_region(self):
        for key, value in (
            ("goal_region_label", "lounge chairs"),
            ("goal_region_bbox_2d", [375, 548, 691, 658]),
        ):
            payload = self.payload()
            payload[key] = value
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    self.parser.parse(
                        payload=payload,
                        image_width=640,
                        image_height=480,
                        source_image_sha256="image-sha256",
                    )


if __name__ == "__main__":
    unittest.main()
