import unittest
from unittest.mock import Mock, patch

from vlnce_baselines.utils.api import LaViRA_API


class ApiError(RuntimeError):
    def __init__(self, *, code="", status_code=400):
        super().__init__(code)
        self.body = {"code": code, "type": code, "message": code}
        self.status_code = status_code


def api_with(side_effect):
    api = LaViRA_API.__new__(LaViRA_API)
    api.la_client = None
    api.va_client = Mock()
    api.va_client.chat.completions.create.side_effect = side_effect
    api.va_model_name = "model"
    api.reset_stats()
    return api


class ApiRetryTest(unittest.TestCase):
    @patch("time.sleep")
    def test_arrearage_fails_immediately(self, sleep):
        api = api_with(ApiError(code="Arrearage"))
        with self.assertRaises(ApiError):
            api.generate([{"role": "user", "content": "test"}])
        self.assertEqual(api.va_client.chat.completions.create.call_count, 1)
        sleep.assert_not_called()

    @patch("time.sleep")
    def test_transient_failure_has_bounded_retries(self, sleep):
        api = api_with(ApiError(code="temporary"))
        with self.assertRaises(ApiError):
            api.generate([{"role": "user", "content": "test"}])
        self.assertEqual(api.va_client.chat.completions.create.call_count, 3)
        self.assertEqual(sleep.call_count, 2)


if __name__ == "__main__":
    unittest.main()
