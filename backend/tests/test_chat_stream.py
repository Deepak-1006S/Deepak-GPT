import json
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from pydantic import ValidationError
from fastapi.testclient import TestClient

from backend.main import app
from app.core.config import settings
from app.schemas.chat import ChatRequest
import app.services.ai_service as ai_service_module


OriginalAsyncClient = httpx.AsyncClient


class EventStream(httpx.AsyncByteStream):
    async def __aiter__(self):
        events = [
            {"choices": [{"delta": {"content": "first "}}]},
            {"choices": [{"delta": {"content": "second"}}]},
        ]
        for event in events:
            yield f"data: {json.dumps(event)}\n\n".encode()
        yield b"data: [DONE]\n\n"


class FailingEventStream(httpx.AsyncByteStream):
    async def __aiter__(self):
        yield (
            b'data: {"choices":[{"delta":{"content":"partial"},"finish_reason":null}]}\n\n'
        )
        raise httpx.ReadTimeout("sensitive provider detail")


class ChatStreamTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def create_mock_client(self, provider):
        transport = httpx.MockTransport(provider)

        def create_client(*args, **kwargs):
            kwargs["transport"] = transport
            return OriginalAsyncClient(*args, **kwargs)

        return create_client

    def test_normal_chat_request_uses_defaults(self):
        request = ChatRequest.model_validate({"message": "  Explain this code  "})

        self.assertEqual(request.message, "Explain this code")
        self.assertEqual(request.language, "Python")
        self.assertEqual(request.mode, "generate")
        self.assertEqual(request.history, [])

    def test_empty_current_message_is_rejected(self):
        with self.assertRaises(ValidationError):
            ChatRequest.model_validate({"message": ""})

    def test_whitespace_current_message_is_rejected(self):
        with self.assertRaises(ValidationError):
            ChatRequest.model_validate({"message": " \t\n "})

    def test_empty_assistant_history_turn_is_removed_without_mutation(self):
        history = [
            {"role": "user", "content": "question"},
            {"role": "assistant", "content": " \n "},
        ]
        original_history = [turn.copy() for turn in history]

        request = ChatRequest.model_validate(
            {"message": "follow-up", "history": history}
        )

        self.assertEqual(
            [(turn.role, turn.content) for turn in request.history],
            [("user", "question")],
        )
        self.assertEqual(history, original_history)

    def test_empty_user_history_turn_is_removed(self):
        request = ChatRequest.model_validate(
            {
                "message": "follow-up",
                "history": [{"role": "user", "content": "  "}],
            }
        )

        self.assertEqual(request.history, [])

    def test_invalid_history_role_is_rejected(self):
        with self.assertRaises(ValidationError):
            ChatRequest.model_validate(
                {
                    "message": "follow-up",
                    "history": [{"role": "system", "content": "invalid role"}],
                }
            )

    def test_invalid_role_is_rejected_even_when_content_is_blank(self):
        with self.assertRaises(ValidationError):
            ChatRequest.model_validate(
                {
                    "message": "follow-up",
                    "history": [{"role": "system", "content": " "}],
                }
            )

    def test_non_string_history_content_is_rejected(self):
        with self.assertRaises(ValidationError):
            ChatRequest.model_validate(
                {
                    "message": "follow-up",
                    "history": [{"role": "assistant", "content": 123}],
                }
            )

    def test_more_than_40_history_turns_is_rejected(self):
        with self.assertRaises(ValidationError):
            ChatRequest.model_validate(
                {
                    "message": "follow-up",
                    "history": [
                        {"role": "user", "content": "question"} for _ in range(41)
                    ],
                }
            )

    def test_history_turn_over_configured_character_limit_is_rejected(self):
        with self.assertRaises(ValidationError):
            ChatRequest.model_validate(
                {
                    "message": "follow-up",
                    "history": [
                        {
                            "role": "assistant",
                            "content": "x" * (settings.max_message_chars + 1),
                        }
                    ],
                }
            )

    def test_long_code_history_within_configured_limit_is_accepted(self):
        code = "def calculate_total(items):\n    return sum(items)\n"
        request = ChatRequest.model_validate(
            {
                "message": "Explain the implementation",
                "history": [
                    {
                        "role": "user",
                        "content": f"Review this Python code:\n```python\n{code}```",
                    },
                    {
                        "role": "assistant",
                        "content": "It sums the values in the iterable.",
                    },
                ],
            }
        )

        self.assertEqual(len(request.history), 2)

    def test_retry_after_is_finite_and_bounded(self):
        response = httpx.Response(503, headers={"Retry-After": "NaN"})

        with patch.object(ai_service_module.random, "uniform", return_value=0.25):
            delay = ai_service_module.ai_service._retry_delay(3, response)

        self.assertEqual(delay, 8.25)

    def test_health_reports_provider_configuration_without_secrets(self):
        with (
            patch.object(settings, "ai_provider", "openai"),
            patch.object(settings, "ai_model", "configured-model"),
            patch.object(settings, "ai_api_key", "private-test-key"),
        ):
            response = self.client.get("/api/health")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["ai_provider_configured"])
        self.assertEqual(response.json()["max_message_chars"], settings.max_message_chars)
        self.assertEqual(response.json()["max_history_turns"], 40)
        self.assertNotIn("private-test-key", response.text)

    def test_stream_requires_provider_configuration(self):
        with (
            patch.object(settings, "ai_provider", ""),
            patch.object(settings, "ai_model", ""),
            patch.object(settings, "ai_api_key", ""),
        ):
            response = self.client.post(
                "/api/chat/stream",
                json={"message": "Generate a function", "mode": "generate"},
            )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["error"]["code"], "ai_not_configured")

    def test_gemini_configuration_uses_openai_compatible_endpoint(self):
        with (
            patch.object(settings, "ai_provider", "gemini"),
            patch.object(settings, "ai_model", "gemini-4-hydrogen"),
            patch.object(settings, "ai_api_key", "test-key"),
            patch.object(
                settings,
                "ai_base_url",
                "https://generativelanguage.googleapis.com/v1beta/openai",
            ),
        ):
            self.assertTrue(settings.ai_provider_configured)
            self.assertEqual(
                ai_service_module.ai_service._endpoint(),
                "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
            )

    def test_groq_configuration_uses_configured_openai_compatible_endpoint(self):
        with (
            patch.object(settings, "ai_provider", "groq"),
            patch.object(settings, "ai_model", "openai/gpt-oss-20b"),
            patch.object(settings, "ai_api_key", "private-test-key"),
            patch.object(
                settings, "ai_base_url", "https://api.groq.com/openai/v1"
            ),
        ):
            self.assertTrue(settings.ai_provider_configured)
            self.assertEqual(
                ai_service_module.ai_service._endpoint(),
                "https://api.groq.com/openai/v1/chat/completions",
            )

    def test_stream_404_explains_endpoint_and_model_mismatch(self):
        async def provider(_request):
            return httpx.Response(404)

        with (
            patch.object(settings, "ai_provider", "gemini"),
            patch.object(settings, "ai_model", "gemini-4-hydrogen"),
            patch.object(settings, "ai_api_key", "test-key"),
            patch.object(
                settings,
                "ai_base_url",
                "https://generativelanguage.googleapis.com/v1beta/openai",
            ),
            patch.object(
                ai_service_module.httpx,
                "AsyncClient",
                side_effect=self.create_mock_client(provider),
            ),
        ):
            response = self.client.post(
                "/api/chat/stream",
                json={"message": "Test 404 handling", "mode": "generate"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn("event: error", response.text)
        self.assertIn("Verify AI_BASE_URL", response.text)
        self.assertIn("AI_MODEL", response.text)

    def test_stream_relays_provider_deltas_and_completion(self):
        async def provider(request):
            self.assertEqual(
                str(request.url), "https://provider.test/v1/chat/completions"
            )
            self.assertEqual(request.headers["authorization"], "Bearer private-test-key")
            self.assertTrue(json.loads(request.content)["stream"])
            return httpx.Response(200, stream=EventStream())

        with (
            patch.object(settings, "ai_provider", "openai"),
            patch.object(settings, "ai_model", "configured-model"),
            patch.object(settings, "ai_api_key", "private-test-key"),
            patch.object(settings, "ai_base_url", "https://provider.test/v1"),
            patch.object(
                ai_service_module.httpx,
                "AsyncClient",
                side_effect=self.create_mock_client(provider),
            ),
        ):
            response = self.client.post(
                "/api/chat/stream",
                json={"message": "Generate a function", "mode": "generate"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn("event: delta", response.text)
        self.assertIn('"content": "first "', response.text)
        self.assertIn('"content": "second"', response.text)
        self.assertIn("event: done", response.text)
        self.assertNotIn("private-test-key", response.text)

    def test_stream_retries_503_and_returns_safe_error_event(self):
        attempts = 0

        async def provider(_request):
            nonlocal attempts
            attempts += 1
            return httpx.Response(
                503,
                json={"error": {"message": "private provider detail"}},
            )

        with (
            patch.object(settings, "ai_provider", "openai"),
            patch.object(settings, "ai_model", "configured-model"),
            patch.object(settings, "ai_api_key", "private-test-key"),
            patch.object(settings, "ai_base_url", "https://provider.test/v1"),
            patch.object(
                ai_service_module.httpx,
                "AsyncClient",
                side_effect=self.create_mock_client(provider),
            ),
            patch.object(ai_service_module.asyncio, "sleep", new_callable=AsyncMock),
        ):
            response = self.client.post(
                "/api/chat/stream",
                json={"message": "Generate a function"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(attempts, ai_service_module.MAX_TRANSIENT_RETRIES + 1)
        self.assertIn("event: error", response.text)
        self.assertIn("temporarily unavailable (HTTP 503)", response.text)
        self.assertNotIn("private provider detail", response.text)
        self.assertNotIn("private-test-key", response.text)

    def test_stream_retries_429(self):
        attempts = 0

        async def provider(_request):
            nonlocal attempts
            attempts += 1
            return httpx.Response(429)

        with (
            patch.object(settings, "ai_provider", "openai"),
            patch.object(settings, "ai_model", "configured-model"),
            patch.object(settings, "ai_api_key", "private-test-key"),
            patch.object(settings, "ai_base_url", "https://provider.test/v1"),
            patch.object(
                ai_service_module.httpx,
                "AsyncClient",
                side_effect=self.create_mock_client(provider),
            ),
            patch.object(ai_service_module.asyncio, "sleep", new_callable=AsyncMock),
        ):
            response = self.client.post(
                "/api/chat/stream",
                json={"message": "Generate a function"},
            )

        self.assertEqual(attempts, ai_service_module.MAX_TRANSIENT_RETRIES + 1)
        self.assertIn("rate limit was reached (HTTP 429)", response.text)

    def test_stream_retries_connection_timeout_before_response(self):
        attempts = 0

        async def provider(_request):
            nonlocal attempts
            attempts += 1
            raise httpx.ConnectTimeout("private connection detail")

        with (
            patch.object(settings, "ai_provider", "openai"),
            patch.object(settings, "ai_model", "configured-model"),
            patch.object(settings, "ai_api_key", "private-test-key"),
            patch.object(settings, "ai_base_url", "https://provider.test/v1"),
            patch.object(
                ai_service_module.httpx,
                "AsyncClient",
                side_effect=self.create_mock_client(provider),
            ),
            patch.object(ai_service_module.asyncio, "sleep", new_callable=AsyncMock),
        ):
            response = self.client.post(
                "/api/chat/stream",
                json={"message": "Generate a function"},
            )

        self.assertEqual(attempts, ai_service_module.MAX_TRANSIENT_RETRIES + 1)
        self.assertIn("event: error", response.text)
        self.assertIn("timed out", response.text)
        self.assertNotIn("private connection detail", response.text)

    def test_stream_failure_after_first_delta_is_not_retried(self):
        attempts = 0

        async def provider(_request):
            nonlocal attempts
            attempts += 1
            return httpx.Response(200, stream=FailingEventStream())

        with (
            patch.object(settings, "ai_provider", "openai"),
            patch.object(settings, "ai_model", "configured-model"),
            patch.object(settings, "ai_api_key", "private-test-key"),
            patch.object(settings, "ai_base_url", "https://provider.test/v1"),
            patch.object(
                ai_service_module.httpx,
                "AsyncClient",
                side_effect=self.create_mock_client(provider),
            ),
        ):
            response = self.client.post(
                "/api/chat/stream",
                json={"message": "Generate a function"},
            )

        self.assertEqual(attempts, 1)
        self.assertIn("event: delta", response.text)
        self.assertIn('"content": "partial"', response.text)
        self.assertIn("event: error", response.text)
        self.assertNotIn("sensitive provider detail", response.text)

    def test_development_validation_errors_include_field_and_type(self):
        with patch.object(settings, "app_env", "development"):
            response = self.client.post(
                "/api/chat/stream",
                json={"message": "valid", "mode": "unknown"},
            )

        self.assertEqual(response.status_code, 422)
        error = response.json()["error"]
        self.assertEqual(error["code"], "validation_error")
        self.assertEqual(error["details"][0]["field"], "body.mode")
        self.assertEqual(error["details"][0]["type"], "literal_error")

    def test_production_validation_errors_are_generic(self):
        with patch.object(settings, "app_env", "production"):
            response = self.client.post(
                "/api/chat/stream",
                json={"message": "valid", "mode": "unknown"},
            )

        self.assertEqual(
            response.json(),
            {"error": {"code": "validation_error", "message": "Invalid request"}},
        )

    def test_stream_rejects_empty_message(self):
        response = self.client.post(
            "/api/chat/stream",
            json={"message": " ", "mode": "generate"},
        )
        self.assertEqual(response.status_code, 422)

    def test_stream_validates_mode(self):
        response = self.client.post(
            "/api/chat/stream",
            json={"message": "Generate a function", "mode": "unknown"},
        )
        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
