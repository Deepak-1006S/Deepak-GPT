import asyncio
import json
import unittest
from contextlib import ExitStack
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from backend.main import app
from app.core.config import settings
import app.services.code_execution_service as code_execution_service_module


OriginalAsyncClient = httpx.AsyncClient
LANGUAGES = [
    {"id": 101, "name": "Python (3.14.0)"},
    {"id": 102, "name": "JavaScript (Node 22.0.0)"},
    {"id": 103, "name": "C (GCC 14.1.0)"},
    {"id": 104, "name": "C++ (GCC 14.1.0)"},
    {"id": 105, "name": "Java (OpenJDK 25.0.0)"},
    {"id": 106, "name": "PHP (8.4.0)"},
]


def judge0_result(
    description="Accepted",
    stdout="Hello Deepak\n",
    stderr=None,
    compile_output=None,
    message=None,
):
    return {
        "status": {"id": 3, "description": description},
        "stdout": stdout,
        "stderr": stderr,
        "compile_output": compile_output,
        "time": "0.001",
        "memory": 380,
        "message": message,
    }


class CodeExecutionTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        code_execution_service_module.code_execution_service.reset_language_cache()
        code_execution_service_module.execution_rate_limiter.reset()

    def tearDown(self):
        code_execution_service_module.code_execution_service.reset_language_cache()
        code_execution_service_module.execution_rate_limiter.reset()

    def create_mock_client(self, provider):
        transport = httpx.MockTransport(provider)

        def create_client(*args, **kwargs):
            kwargs["transport"] = transport
            return OriginalAsyncClient(*args, **kwargs)

        return create_client

    def post_execution(self, provider, payload, settings_overrides=None):
        overrides = {
            "judge0_api_url": "https://judge0.test",
            "judge0_auth_token": "",
            "code_execution_request_timeout_seconds": 2,
            "code_execution_poll_timeout_seconds": 1,
            "code_execution_poll_interval_seconds": 0.01,
            "code_execution_rate_limit": 100,
        }
        overrides.update(settings_overrides or {})
        with ExitStack() as stack:
            for name, value in overrides.items():
                stack.enter_context(patch.object(settings, name, value))
            stack.enter_context(
                patch.object(
                    code_execution_service_module.httpx,
                    "AsyncClient",
                    side_effect=self.create_mock_client(provider),
                )
            )
            return self.client.post("/api/code/execute", json=payload)

    def test_supported_languages_are_resolved_from_judge0(self):
        submitted = []
        language_requests = 0

        async def provider(request):
            nonlocal language_requests
            if request.url.path == "/languages/":
                language_requests += 1
                return httpx.Response(200, json=LANGUAGES)
            if request.url.path == "/submissions/":
                submitted.append(json.loads(request.content))
                return httpx.Response(201, json={"token": "test-token"})
            if request.url.path == "/submissions/test-token":
                return httpx.Response(200, json=judge0_result())
            return httpx.Response(404)

        for language, expected_id in zip(
            ("python", "javascript", "c", "cpp", "java", "php"),
            (101, 102, 103, 104, 105, 106),
        ):
            code_execution_service_module.execution_rate_limiter.reset()
            response = self.post_execution(
                provider,
                {"language": language, "code": "print('hello')", "stdin": ""},
            )
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["status"], "completed")
            self.assertEqual(submitted[-1]["language_id"], expected_id)

        self.assertEqual(language_requests, 1)
        self.assertEqual(len(submitted), 6)
        self.assertFalse(submitted[0]["enable_network"])
        self.assertEqual(submitted[0]["cpu_time_limit"], 2)
        self.assertEqual(submitted[0]["wall_time_limit"], 10)
        self.assertEqual(submitted[0]["memory_limit"], 128000)

    def test_successful_execution_passes_stdin_and_normalizes_output(self):
        submitted = {}

        async def provider(request):
            if request.url.path == "/languages/":
                return httpx.Response(200, json=LANGUAGES)
            if request.url.path == "/submissions/":
                submitted.update(json.loads(request.content))
                return httpx.Response(201, json={"token": "stdin-token"})
            if request.url.path == "/submissions/stdin-token":
                return httpx.Response(
                    200,
                    json=judge0_result(stdout="Received: Deepak\n"),
                )
            return httpx.Response(404)

        response = self.post_execution(
            provider,
            {"language": "py", "code": "print(input())", "stdin": "Deepak"},
        )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(submitted["stdin"], "Deepak")
        self.assertEqual(
            response.json(),
            {
                "status": "completed",
                "execution_status": "Accepted",
                "stdout": "Received: Deepak\n",
                "stderr": None,
                "compile_output": None,
                "execution_time": "0.001",
                "memory": 380.0,
                "message": None,
            },
        )

    def test_empty_and_whitespace_code_are_rejected(self):
        for code in ("", " \t\n"):
            with self.subTest(code=repr(code)):
                response = self.post_execution(
                    lambda _request: httpx.Response(500),
                    {"language": "python", "code": code, "stdin": ""},
                )
                self.assertEqual(response.status_code, 422)

    def test_invalid_language_is_rejected(self):
        response = self.post_execution(
            lambda _request: httpx.Response(500),
            {"language": "rust", "code": "fn main() {}", "stdin": ""},
        )

        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["error"]["code"], "validation_error")
        self.assertIn("Unsupported language", response.json()["error"]["message"])

    def test_non_string_source_and_stdin_are_rejected(self):
        for payload in (
            {"language": "python", "code": 42, "stdin": ""},
            {"language": "python", "code": "print(1)", "stdin": 42},
        ):
            with self.subTest(payload=payload):
                response = self.post_execution(
                    lambda _request: httpx.Response(500), payload
                )
                self.assertEqual(response.status_code, 422)

    def test_oversized_source_is_rejected_by_utf8_byte_limit(self):
        response = self.post_execution(
            lambda _request: httpx.Response(500),
            {"language": "python", "code": "é" * 10241, "stdin": ""},
        )

        self.assertEqual(response.status_code, 422)

    def test_oversized_stdin_is_rejected(self):
        response = self.post_execution(
            lambda _request: httpx.Response(500),
            {"language": "python", "code": "print(input())", "stdin": "x" * 16385},
        )

        self.assertEqual(response.status_code, 422)

    def test_missing_language_on_judge0_is_reported_as_unsupported(self):
        async def provider(request):
            if request.url.path == "/languages/":
                return httpx.Response(200, json=[{"id": 1, "name": "Go (1.0)"}])
            return httpx.Response(500)

        response = self.post_execution(
            provider,
            {"language": "python", "code": "print(1)", "stdin": ""},
        )

        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            response.json()["error"]["code"], "unsupported_execution_language"
        )

    def test_compilation_error_is_returned_as_failed_execution(self):
        async def provider(request):
            if request.url.path == "/languages/":
                return httpx.Response(200, json=LANGUAGES)
            if request.url.path == "/submissions/":
                return httpx.Response(201, json={"token": "compile-token"})
            if request.url.path == "/submissions/compile-token":
                return httpx.Response(
                    200,
                    json=judge0_result(
                        description="Compilation Error",
                        stdout=None,
                        compile_output="missing semicolon",
                    ),
                )
            return httpx.Response(404)

        response = self.post_execution(
            provider,
            {"language": "c", "code": "int main() {", "stdin": ""},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "failed")
        self.assertEqual(response.json()["execution_status"], "Compilation Error")
        self.assertEqual(response.json()["compile_output"], "missing semicolon")

    def test_runtime_error_is_returned_as_failed_execution(self):
        async def provider(request):
            if request.url.path == "/languages/":
                return httpx.Response(200, json=LANGUAGES)
            if request.url.path == "/submissions/":
                return httpx.Response(201, json={"token": "runtime-token"})
            if request.url.path == "/submissions/runtime-token":
                return httpx.Response(
                    200,
                    json=judge0_result(
                        description="Runtime Error (NZEC)",
                        stdout=None,
                        stderr="Traceback: ZeroDivisionError",
                    ),
                )
            return httpx.Response(404)

        response = self.post_execution(
            provider,
            {"language": "python", "code": "1 / 0", "stdin": ""},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "failed")
        self.assertEqual(response.json()["stderr"], "Traceback: ZeroDivisionError")

    def test_time_limit_exceeded_is_not_reported_as_success(self):
        async def provider(request):
            if request.url.path == "/languages/":
                return httpx.Response(200, json=LANGUAGES)
            if request.url.path == "/submissions/":
                return httpx.Response(201, json={"token": "time-limit-token"})
            if request.url.path == "/submissions/time-limit-token":
                return httpx.Response(
                    200,
                    json=judge0_result(
                        description="Time Limit Exceeded",
                        stdout=None,
                    ),
                )
            return httpx.Response(404)

        response = self.post_execution(
            provider,
            {"language": "python", "code": "while True: pass", "stdin": ""},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "failed")
        self.assertEqual(response.json()["execution_status"], "Time Limit Exceeded")

    def test_judge0_503_and_queue_full_429_return_safe_errors(self):
        for upstream_status in (503, 429):
            with self.subTest(upstream_status=upstream_status):
                response = self.post_execution(
                    lambda _request: httpx.Response(upstream_status),
                    {"language": "python", "code": "print(1)", "stdin": ""},
                )
                self.assertEqual(response.status_code, 503)
                self.assertEqual(
                    response.json()["error"]["code"],
                    "code_execution_unavailable",
                )
                self.assertNotIn("Judge0 internal", response.text)

    def test_judge0_timeout_returns_safe_service_error(self):
        async def provider(_request):
            raise httpx.ConnectTimeout("private connection detail")

        response = self.post_execution(
            provider,
            {"language": "python", "code": "print(1)", "stdin": ""},
        )

        self.assertEqual(response.status_code, 503)
        self.assertIn("did not respond in time", response.json()["error"]["message"])
        self.assertNotIn("private connection detail", response.text)

    def test_polling_timeout_returns_pending_not_success(self):
        async def provider(request):
            if request.url.path == "/languages/":
                return httpx.Response(200, json=LANGUAGES)
            if request.url.path == "/submissions/":
                return httpx.Response(201, json={"token": "queued-token"})
            if request.url.path == "/submissions/queued-token":
                await asyncio.sleep(0.01)
                return httpx.Response(
                    200,
                    json={
                        "status": {"id": 1, "description": "In Queue"},
                    },
                )
            return httpx.Response(404)

        response = self.post_execution(
            provider,
            {"language": "python", "code": "while True: pass", "stdin": ""},
            {"code_execution_poll_timeout_seconds": 0.001},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "queued")
        self.assertNotEqual(response.json()["status"], "completed")

    def test_execution_rate_limit_returns_retry_after(self):
        async def provider(request):
            if request.url.path == "/languages/":
                return httpx.Response(200, json=LANGUAGES)
            if request.url.path == "/submissions/":
                return httpx.Response(201, json={"token": "rate-token"})
            if request.url.path == "/submissions/rate-token":
                return httpx.Response(200, json=judge0_result())
            return httpx.Response(404)

        payload = {"language": "python", "code": "print(1)", "stdin": ""}
        first = self.post_execution(
            provider, payload, {"code_execution_rate_limit": 1}
        )
        second = self.post_execution(
            provider, payload, {"code_execution_rate_limit": 1}
        )

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 429)
        self.assertEqual(
            second.json()["error"]["code"], "code_execution_rate_limited"
        )
        self.assertIn("Retry-After", second.headers)


if __name__ == "__main__":
    unittest.main()
