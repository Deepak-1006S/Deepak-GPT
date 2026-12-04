import json
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from backend.main import app
from app.core.config import settings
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


class ChatStreamTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_health_reports_provider_configuration_without_secrets(self):
        with (
            patch.object(settings, "ai_provider", "openai"),
            patch.object(settings, "ai_model", "configured-model"),
            patch.object(settings, "ai_api_key", "private-test-key"),
        ):
            response = self.client.get("/api/health")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["ai_provider_configured"])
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

    def test_stream_404_explains_endpoint_and_model_mismatch(self):
        async def provider(_request):
            return httpx.Response(404)

        transport = httpx.MockTransport(provider)

        def create_client(*args, **kwargs):
            kwargs["transport"] = transport
            return OriginalAsyncClient(*args, **kwargs)

        with (
            patch.object(settings, "ai_provider", "gemini"),
            patch.object(settings, "ai_model", "gemini-4-hydrogen"),
            patch.object(settings, "ai_api_key", "test-key"),
            patch.object(
                settings,
                "ai_base_url",
                "https://generativelanguage.googleapis.com/v1beta/openai",
            ),
            patch.object(ai_service_module.httpx, "AsyncClient", side_effect=create_client),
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

        transport = httpx.MockTransport(provider)

        def create_client(*args, **kwargs):
            kwargs["transport"] = transport
            return OriginalAsyncClient(*args, **kwargs)

        with (
            patch.object(settings, "ai_provider", "openai"),
            patch.object(settings, "ai_model", "configured-model"),
            patch.object(settings, "ai_api_key", "private-test-key"),
            patch.object(settings, "ai_base_url", "https://provider.test/v1"),
            patch.object(ai_service_module.httpx, "AsyncClient", side_effect=create_client),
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
