import json
import unittest

from eval_scripts.run_exp067 import PROTOCOL_PATH, prepare_prefix


class Exp067RunnerTest(unittest.TestCase):
    def test_frozen_prefix_matches_protocol(self):
        protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
        prefix = prepare_prefix(protocol)
        self.assertTrue(prefix.is_file())
        self.assertEqual(len(prefix.read_text(encoding="utf-8").splitlines()), 20)


if __name__ == "__main__":
    unittest.main()
