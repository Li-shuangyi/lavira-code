import unittest

from run_mp import require_all_workers_succeeded


class RunMpFailurePropagationTest(unittest.TestCase):
    def test_all_workers_must_succeed(self):
        require_all_workers_succeeded([True, True])
        with self.assertRaisesRegex(RuntimeError, r"\[1, 3\]"):
            require_all_workers_succeeded([True, False, True, False])


if __name__ == "__main__":
    unittest.main()
