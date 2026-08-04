import unittest

from vlnce_baselines.evidence.contracts import SCHEMA_NAME
from vlnce_baselines.evidence.schema_consumer import (
    EnvelopeConsumerPolicy,
    EnvelopeSchemaConsumer,
    UnsupportedEnvelopeSchema,
)


def envelope_record(version, decision_kind, action=None):
    return {
        "schema_name": SCHEMA_NAME,
        "schema_version": version,
        "proposal": {
            "decision_kind": decision_kind,
            "action": action,
        },
    }


class EnvelopeSchemaConsumerTest(unittest.TestCase):
    def test_authoritative_1_1_consumer_rejects_1_2(self):
        consumer = EnvelopeSchemaConsumer(
            policy=EnvelopeConsumerPolicy.AUTHORITATIVE,
            supported_versions=("1.1.0",),
        )

        with self.assertRaisesRegex(
            UnsupportedEnvelopeSchema,
            "unsupported schema_version",
        ):
            consumer.consume(
                envelope_record("1.2.0", "interaction_action")
            )

        self.assertEqual(consumer.audits, [])

    def test_observability_1_1_consumer_skips_1_2_with_audit(self):
        consumer = EnvelopeSchemaConsumer(
            policy=EnvelopeConsumerPolicy.OBSERVABILITY,
            supported_versions=("1.1.0",),
        )

        result = consumer.consume(
            envelope_record("1.2.0", "interaction_action")
        )

        self.assertIsNone(result)
        self.assertEqual(len(consumer.audits), 1)
        self.assertEqual(consumer.audits[0].action, "skipped")
        self.assertEqual(
            consumer.audits[0].schema_version,
            "1.2.0",
        )

    def test_1_2_consumer_dispatches_on_decision_kind(self):
        consumer = EnvelopeSchemaConsumer(
            policy=EnvelopeConsumerPolicy.AUTHORITATIVE,
            supported_versions=("1.2.0",),
        )
        interaction = envelope_record(
            "1.2.0",
            "interaction_action",
        )

        self.assertIs(consumer.consume(interaction), interaction)
        with self.assertRaisesRegex(
            UnsupportedEnvelopeSchema,
            "invalid for schema_version",
        ):
            consumer.consume(
                envelope_record("1.2.0", "language_action")
            )

    def test_unknown_schema_name_never_silently_passes(self):
        consumer = EnvelopeSchemaConsumer(
            policy=EnvelopeConsumerPolicy.OBSERVABILITY,
            supported_versions=("1.1.0",),
        )
        record = envelope_record("1.1.0", "language_action")
        record["schema_name"] = "other.schema"

        self.assertIsNone(consumer.consume(record))
        self.assertIn(
            "unsupported schema_name",
            consumer.audits[0].reason,
        )

    def test_2_0_is_exactly_routed_to_enforced_boundary_kinds(self):
        consumer = EnvelopeSchemaConsumer(
            policy=EnvelopeConsumerPolicy.AUTHORITATIVE,
            supported_versions=("2.0.0",),
        )
        recovery = envelope_record("2.0.0", "recovery_action")

        self.assertIs(consumer.consume(recovery), recovery)
        with self.assertRaisesRegex(
            UnsupportedEnvelopeSchema,
            "invalid for schema_version",
        ):
            consumer.consume(
                envelope_record("2.0.0", "vision_action")
            )

    def test_3_0_is_exactly_routed_to_vision_stop(self):
        consumer = EnvelopeSchemaConsumer(
            policy=EnvelopeConsumerPolicy.AUTHORITATIVE,
            supported_versions=("3.0.0",),
        )
        stop = envelope_record("3.0.0", "vision_action", "STOP")

        self.assertIs(consumer.consume(stop), stop)
        with self.assertRaisesRegex(
            UnsupportedEnvelopeSchema,
            "invalid for schema_version",
        ):
            consumer.consume(
                envelope_record("3.0.0", "vision_action", "NAVIGATE")
            )


if __name__ == "__main__":
    unittest.main()
