import asyncio
import logging
import math
import re
import threading
import time
from collections import OrderedDict, deque
from collections.abc import Mapping
from urllib.parse import quote, urlsplit

import httpx

from app.core.config import settings
from app.schemas.code_execution import CodeExecutionRequest, CodeExecutionResponse
from app.utils.errors import (
    CodeExecutionRateLimitError,
    CodeExecutionUnavailableError,
    CodeExecutionUnsupportedLanguageError,
)


logger = logging.getLogger(__name__)
LANGUAGE_PATTERNS = {
    "python": re.compile(r"^python(?:\s*\(|$)", re.IGNORECASE),
    "javascript": re.compile(r"^javascript(?:\s*\(|$)", re.IGNORECASE),
    "c": re.compile(r"^c\s*\(", re.IGNORECASE),
    "cpp": re.compile(r"^c\+\+(?:\s*\(|$)", re.IGNORECASE),
    "java": re.compile(r"^java(?:\s*\(|$)", re.IGNORECASE),
    "php": re.compile(r"^php(?:\s*\(|$)", re.IGNORECASE),
}
PENDING_STATUSES = {"in queue", "processing"}
LANGUAGE_CACHE_SECONDS = 600
MAX_LANGUAGE_TOKEN_LENGTH = 128


class CodeExecutionService:
    def __init__(self) -> None:
        self._language_cache: dict[str, int] = {}
        self._language_cache_expires_at = 0.0
        self._language_cache_lock = threading.Lock()

    def reset_language_cache(self) -> None:
        with self._language_cache_lock:
            self._language_cache = {}
            self._language_cache_expires_at = 0.0

    def _base_url(self) -> str:
        parts = urlsplit(settings.judge0_api_url)
        if (
            parts.scheme not in {"http", "https"}
            or not parts.netloc
            or parts.username
            or parts.password
            or parts.query
            or parts.fragment
        ):
            raise CodeExecutionUnavailableError(
                "Judge0 is not configured with a valid API URL."
            )
        if settings.judge0_auth_token and parts.scheme != "https":
            raise CodeExecutionUnavailableError(
                "Judge0 credentials require an HTTPS API URL."
            )
        return settings.judge0_api_url

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if settings.judge0_auth_token:
            headers["X-Auth-Token"] = settings.judge0_auth_token
        return headers

    def _check_response(self, response: httpx.Response, operation: str) -> None:
        if response.status_code < 400:
            return
        logger.warning(
            "Judge0 %s request returned HTTP %d",
            operation,
            response.status_code,
        )
        if response.status_code in {429, 503}:
            raise CodeExecutionUnavailableError(
                "Judge0 is busy or its current usage limit was reached. Try again shortly."
            )
        if response.status_code in {401, 403}:
            raise CodeExecutionUnavailableError(
                "Judge0 rejected the configured credentials. Check the backend Judge0 settings."
            )
        if response.status_code == 404:
            raise CodeExecutionUnavailableError(
                "The configured Judge0 API does not provide the requested endpoint."
            )
        raise CodeExecutionUnavailableError(
            "Judge0 could not accept or return this execution."
        )

    @staticmethod
    def _version(name: str) -> tuple[int, ...]:
        match = re.search(r"\d+(?:\.\d+)+", name)
        if not match:
            return ()
        return tuple(int(part) for part in match.group().split("."))

    def _language_ids(self, languages: object) -> dict[str, int]:
        if not isinstance(languages, list):
            raise CodeExecutionUnavailableError(
                "Judge0 returned an invalid language list."
            )

        candidates: dict[str, list[tuple[tuple[int, ...], str, int]]] = {
            language: [] for language in LANGUAGE_PATTERNS
        }
        for language in languages:
            if not isinstance(language, Mapping):
                continue
            language_id = language.get("id")
            name = language.get("name")
            if type(language_id) is not int or language_id < 1 or not isinstance(name, str):
                continue
            for canonical, pattern in LANGUAGE_PATTERNS.items():
                if pattern.match(name.strip()):
                    candidates[canonical].append(
                        (self._version(name), name.casefold(), language_id)
                    )

        return {
            language: max(versions)[2]
            for language, versions in candidates.items()
            if versions
        }

    async def _get_language_ids(
        self, client: httpx.AsyncClient, base_url: str, headers: dict[str, str]
    ) -> dict[str, int]:
        now = time.monotonic()
        with self._language_cache_lock:
            if now < self._language_cache_expires_at:
                return self._language_cache.copy()

        response = await client.get(f"{base_url}/languages/", headers=headers)
        self._check_response(response, "languages")
        try:
            languages = self._language_ids(response.json())
        except (TypeError, ValueError) as exc:
            raise CodeExecutionUnavailableError(
                "Judge0 returned an invalid language list."
            ) from exc

        with self._language_cache_lock:
            if time.monotonic() >= self._language_cache_expires_at:
                self._language_cache = languages
                self._language_cache_expires_at = (
                    time.monotonic() + LANGUAGE_CACHE_SECONDS
                )
            return self._language_cache.copy()

    def _limited_text(self, value: object) -> str | None:
        if not isinstance(value, str):
            return None
        max_bytes = max(1, settings.code_execution_max_output_bytes)
        encoded = value.encode("utf-8")
        if len(encoded) <= max_bytes:
            return value or None
        truncated = encoded[:max_bytes].decode("utf-8", errors="ignore")
        return f"{truncated}\n[Output truncated]"

    @staticmethod
    def _execution_time(value: object) -> str | None:
        if isinstance(value, (str, int, float)) and not isinstance(value, bool):
            return str(value)[:32]
        return None

    @staticmethod
    def _memory(value: object) -> float | None:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            memory = float(value)
            if math.isfinite(memory) and memory >= 0:
                return memory
        return None

    def _pending_result(self, description: str) -> CodeExecutionResponse:
        state = "queued" if description.casefold() == "in queue" else "running"
        return CodeExecutionResponse(
            status=state,
            execution_status=description,
            message="Judge0 did not finish this execution before the wait limit. Run again to resubmit.",
        )

    def _result(self, result: Mapping[str, object]) -> CodeExecutionResponse:
        status_value = result.get("status")
        if not isinstance(status_value, Mapping):
            raise CodeExecutionUnavailableError(
                "Judge0 returned a result without an execution status."
            )
        description = status_value.get("description")
        if not isinstance(description, str) or not description:
            raise CodeExecutionUnavailableError(
                "Judge0 returned an invalid execution status."
            )

        if description.casefold() in PENDING_STATUSES:
            return self._pending_result(description)

        succeeded = description.casefold() == "accepted"
        message = {
            "internal error": "Judge0 reported an internal execution error.",
            "exec format error": "Judge0 could not start this program.",
        }.get(description.casefold())

        return CodeExecutionResponse(
            status="completed" if succeeded else "failed",
            execution_status=description[:100],
            stdout=self._limited_text(result.get("stdout")),
            stderr=self._limited_text(result.get("stderr")),
            compile_output=self._limited_text(result.get("compile_output")),
            execution_time=self._execution_time(result.get("time")),
            memory=self._memory(result.get("memory")),
            message=message,
        )

    async def execute(
        self, request: CodeExecutionRequest
    ) -> CodeExecutionResponse:
        base_url = self._base_url()
        headers = self._headers()
        timeout = settings.code_execution_request_timeout_seconds

        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(timeout), follow_redirects=False
            ) as client:
                language_ids = await self._get_language_ids(
                    client, base_url, headers
                )
                language_id = language_ids.get(request.language)
                if language_id is None:
                    raise CodeExecutionUnsupportedLanguageError(
                        f"The configured Judge0 instance does not currently support {request.language}."
                    )

                submission = {
                    "source_code": request.code,
                    "language_id": language_id,
                    "stdin": request.stdin,
                    "cpu_time_limit": 2,
                    "cpu_extra_time": 0.5,
                    "wall_time_limit": 10,
                    "memory_limit": 128000,
                    "stack_limit": 64000,
                    "max_processes_and_or_threads": 20,
                    "enable_per_process_and_thread_time_limit": True,
                    "enable_per_process_and_thread_memory_limit": True,
                    "max_file_size": 1024,
                    "enable_network": False,
                }
                response = await client.post(
                    f"{base_url}/submissions/",
                    params={"base64_encoded": "false", "wait": "false"},
                    headers=headers,
                    json=submission,
                )
                self._check_response(response, "submission")
                try:
                    token_value = response.json().get("token")
                except (AttributeError, TypeError, ValueError) as exc:
                    raise CodeExecutionUnavailableError(
                        "Judge0 returned an invalid submission response."
                    ) from exc
                if (
                    not isinstance(token_value, str)
                    or len(token_value) > MAX_LANGUAGE_TOKEN_LENGTH
                    or not re.fullmatch(r"[A-Za-z0-9_-]+", token_value)
                ):
                    raise CodeExecutionUnavailableError(
                        "Judge0 returned an invalid submission token."
                    )

                deadline = (
                    time.monotonic()
                    + max(0.0, settings.code_execution_poll_timeout_seconds)
                )
                last_description = "In Queue"
                submission_url = (
                    f"{base_url}/submissions/{quote(token_value, safe='')}"
                )
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        return self._pending_result(last_description)
                    try:
                        result_response = await client.get(
                            submission_url,
                            params={"base64_encoded": "false"},
                            headers=headers,
                            timeout=min(timeout, remaining),
                        )
                    except httpx.TimeoutException:
                        if time.monotonic() >= deadline:
                            return self._pending_result(last_description)
                        raise
                    self._check_response(result_response, "poll")
                    try:
                        result = result_response.json()
                    except ValueError as exc:
                        raise CodeExecutionUnavailableError(
                            "Judge0 returned an invalid execution result."
                        ) from exc
                    if not isinstance(result, Mapping):
                        raise CodeExecutionUnavailableError(
                            "Judge0 returned an invalid execution result."
                        )

                    status_value = result.get("status")
                    if not isinstance(status_value, Mapping):
                        raise CodeExecutionUnavailableError(
                            "Judge0 returned a result without an execution status."
                        )
                    description = status_value.get("description")
                    if not isinstance(description, str) or not description:
                        raise CodeExecutionUnavailableError(
                            "Judge0 returned an invalid execution status."
                        )
                    if description.casefold() not in PENDING_STATUSES:
                        return self._result(result)

                    last_description = description
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        return self._pending_result(last_description)
                    await asyncio.sleep(
                        min(
                            max(0.01, settings.code_execution_poll_interval_seconds),
                            remaining,
                        )
                    )
        except asyncio.CancelledError:
            raise
        except CodeExecutionUnavailableError:
            raise
        except CodeExecutionUnsupportedLanguageError:
            raise
        except httpx.TimeoutException:
            logger.warning("Judge0 request timed out")
            raise CodeExecutionUnavailableError(
                "Judge0 did not respond in time. Try again shortly."
            ) from None
        except httpx.RequestError:
            logger.warning("Judge0 request could not be completed")
            raise CodeExecutionUnavailableError(
                "Could not connect to Judge0. Check the execution service and try again."
            ) from None


code_execution_service = CodeExecutionService()


class ExecutionRateLimiter:
    MAX_TRACKED_CLIENTS = 4096

    def __init__(self) -> None:
        self._requests: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = threading.Lock()

    def reset(self) -> None:
        with self._lock:
            self._requests.clear()

    def check(self, client_key: str) -> None:
        now = time.monotonic()
        window = max(1, settings.code_execution_rate_window_seconds)
        limit = max(1, settings.code_execution_rate_limit)
        with self._lock:
            requests = self._requests.get(client_key)
            if requests is not None:
                while requests and requests[0] <= now - window:
                    requests.popleft()
                if not requests:
                    self._requests.pop(client_key, None)
                    requests = None

            if requests is None:
                if len(self._requests) >= self.MAX_TRACKED_CLIENTS:
                    expired_keys = [
                        key
                        for key, timestamps in self._requests.items()
                        if not timestamps or timestamps[-1] <= now - window
                    ]
                    for key in expired_keys:
                        self._requests.pop(key, None)
                if len(self._requests) >= self.MAX_TRACKED_CLIENTS:
                    raise CodeExecutionRateLimitError(
                        "Execution service is busy. Try again shortly.",
                        headers={"Retry-After": str(window)},
                    )
                requests = deque()
                self._requests[client_key] = requests

            if len(requests) >= limit:
                retry_after = max(1, math.ceil(requests[0] + window - now))
                raise CodeExecutionRateLimitError(
                    "Execution rate limit reached. Try again shortly.",
                    headers={"Retry-After": str(retry_after)},
                )

            requests.append(now)
            self._requests.move_to_end(client_key)


execution_rate_limiter = ExecutionRateLimiter()
