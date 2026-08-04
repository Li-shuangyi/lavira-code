import tempfile
from pathlib import Path
import unittest

import numpy as np

from vlnce_baselines.utils.visualization import LaViRAVisualizer


class _FakeMapping:
    def create_vlm_map_from_state(self, *args, **kwargs):
        return np.zeros((128, 128, 3), dtype=np.uint8)


class LiveViewRendererTest(unittest.TestCase):
    def test_live_view_renders_without_writing_images(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "images"
            visualizer = LaViRAVisualizer(
                _FakeMapping(),
                visualize=True,
                save_dir=str(output_dir),
                save_images=False,
                live_view=False,
            )
            visualizer.live_view = True
            visualizer.current_episode_id = "187"
            visualizer.instruction = "Stop in front of the red sofa."
            visualizer.destination = "red sofa"
            visualizer._action = "forward"
            frames = []
            visualizer._show_live_frame = frames.append

            visualizer._save_rgb_frame(
                {
                    "rgb": np.zeros((480, 640, 3), dtype=np.uint8),
                    "sensor_pose": np.zeros(3),
                },
                step=78,
                visited_targets=[],
                episode_id="187",
                target_coords=(200, 220),
                la_output={
                    "action": "NAVIGATE",
                    "direction": "forward",
                    "progress_analysis": "Verifying the final landmark.",
                },
            )

            self.assertEqual(len(frames), 1)
            self.assertEqual(np.asarray(frames[0]).shape, (720, 1280, 3))
            self.assertFalse(output_dir.exists())


if __name__ == "__main__":
    unittest.main()
