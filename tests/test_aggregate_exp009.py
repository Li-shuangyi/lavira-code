import unittest

from eval_scripts.aggregate_exp009 import (
    final_patch_status,
    query_approval_state,
)


class AggregateExp009Test(unittest.TestCase):
    def test_missing_query_is_not_reported_as_approved(self):
        self.assertIsNone(query_approval_state([]))

    def test_all_executed_queries_must_be_approved(self):
        self.assertTrue(query_approval_state([{"approved": True}]))
        self.assertFalse(query_approval_state([{"approved": False}]))

    def test_validation_status_supersedes_provisional_fact(self):
        facts = [{"fact_status": "provisional"}]
        validations = [{"fact_status": "confirmed"}]

        self.assertEqual(
            final_patch_status(facts, validations),
            "confirmed",
        )


if __name__ == "__main__":
    unittest.main()
