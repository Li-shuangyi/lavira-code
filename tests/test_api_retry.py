import unittest
from unittest.mock import Mock, patch

from vlnce_baselines.utils.api import (
    API_REQUEST_TIMEOUT_SECONDS,
    LaViRA_API,
)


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
    @patch("vlnce_baselines.utils.api.OpenAI")
    def test_clients_use_one_bounded_request_per_outer_attempt(self, openai):
        LaViRA_API(
            la_api_key="la",
            la_base_url="https://la.invalid",
            va_model_name="va",
            va_api_key="va",
            va_base_url="https://va.invalid",
        )

        self.assertEqual(openai.call_count, 2)
        for call in openai.call_args_list:
            self.assertEqual(
                call.kwargs["timeout"], API_REQUEST_TIMEOUT_SECONDS
            )
            self.assertEqual(call.kwargs["max_retries"], 0)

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
