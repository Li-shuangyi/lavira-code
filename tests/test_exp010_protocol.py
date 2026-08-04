import unittest

from eval_scripts.verify_exp010_protocol import verify


class Exp010ProtocolTest(unittest.TestCase):
    def test_frozen_development_pilot(self):
        result = verify()

        self.assertEqual(result["status"], "verified")
        self.assertEqual(result["episodes"], ["187", "765", "670"])
        self.assertEqual(result["planned_runs"], 3)


if __name__ == "__main__":
    unittest.main()
