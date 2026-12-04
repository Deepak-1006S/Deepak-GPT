import asyncio
import json
import logging
import random
from collections.abc import AsyncGenerator

import httpx

from app.core.config import settings
from app.services.prompt_service import build_messages
from app.utils.errors import AIConfigurationError, AIProviderError


logger = logging.getLogger(__name__)
MAX_TRANSIENT_RETRIES = 3
RETRYABLE_STATUS_CODES = {408, 429, 500, 502, 503, 504}


class AIService:
    def _provider_error(
        self, status_code: int, response_body: bytes = b""
    ) -> AIProviderError:
        detail = ""
        try:
            body = json.loads(response_body)
            provider_error = body.get("error") if isinstance(body, dict) else None
            if isinstance(provider_error, dict):
                detail = provider_error.get("message", "")
            elif isinstance(provider_error, str):
                detail = provider_error
        except (TypeError, ValueError):
            pass

        if not isinstance(detail, str):
            detail = ""
        detail = " ".join(detail.split())
        if settings.ai_api_key:
            detail = detail.replace(settings.ai_api_key, "[redacted]")
        detail = detail[:300]
        logger.warning(
            "AI provider returned HTTP %d%s",
            status_code,
            f": {detail}" if detail else "",
        )

        if status_code == 404:
            return AIProviderError(
                "The AI provider returned HTTP 404. Verify AI_BASE_URL and that "
                "AI_MODEL is available to your provider account."
            )
        if status_code == 503:
            message = "The AI provider is temporarily unavailable (HTTP 503)."
            if detail:
                message = f"{message} {detail}"
            return AIProviderError(f"{message} Try again shortly.")
        if status_code == 429:
            message = "The AI provider rate limit was reached (HTTP 429)."
            if detail:
                message = f"{message} {detail}"
            return AIProviderError(f"{message} Try again shortly.")
        if detail:
            return AIProviderError(
                f"The AI provider returned HTTP {status_code}. {detail}"
            )
        return AIProviderError(
            f"The AI provider returned HTTP {status_code}. "
            "Check the provider credentials and model configuration."
        )

    def _retry_delay(self, response: httpx.Response, attempt: int) -> float:
        retry_after = response.headers.get("Retry-After")
        try:
            delay = float(retry_after) if retry_after else 2**attempt
        except ValueError:
            delay = 2**attempt
        return min(max(delay, 0.0), 8.0) + random.uniform(0.0, 0.25)

    def _endpoint(self) -> str:
        if not settings.ai_provider:
            raise AIConfigurationError(
                "No AI provider is configured. Set AI_PROVIDER, AI_MODEL, AI_API_KEY, "
                "and for compatible providers also set AI_BASE_URL in backend/.env."
            )
        if not settings.ai_model:
            raise AIConfigurationError("AI_MODEL is not configured in backend/.env.")
        if not settings.ai_api_key:
            raise AIConfigurationError("AI_API_KEY is not configured in backend/.env.")

        if settings.ai_provider == "openai":
            base_url = settings.ai_base_url or "https://api.openai.com/v1"
        elif settings.ai_provider in {"compatible", "gemini"}:
            if not settings.ai_base_url:
                raise AIConfigurationError(
                    "AI_BASE_URL is required for Gemini or an OpenAI-compatible provider."
                )
            base_url = settings.ai_base_url
        else:
            raise AIConfigurationError(
                f"Unsupported AI_PROVIDER '{settings.ai_provider}'. "
                "Use 'openai', 'gemini', or 'compatible'."
            )
        return f"{base_url}/chat/completions"

    def _payload(self, request) -> dict:
        return {
            "model": settings.ai_model,
            "messages": build_messages(request, request.history),
            "temperature": 0.2,
        }

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {settings.ai_api_key}",
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
        }

    async def generate(self, request) -> dict[str, str]:
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(settings.ai_timeout_seconds)
            ) as client:
                response = await client.post(
                    self._endpoint(),
                    headers=self._headers(),
                    json=self._payload(request),
                )
        except httpx.TimeoutException:
            logger.exception("AI provider request timed out")
            raise AIProviderError("The AI provider timed out. Try again shortly.")
        except httpx.RequestError as exc:
            logger.exception("AI provider request failed")
            raise AIProviderError("Could not connect to the AI provider.") from exc

        if response.status_code >= 400:
            raise self._provider_error(response.status_code, response.content)

        try:
            data = response.json()
            text = data["choices"][0]["message"]["content"]
        except (
            AttributeError,
            KeyError,
            IndexError,
            TypeError,
            ValueError,
        ):
            raise AIProviderError("The AI provider returned an unexpected response.")

        if not isinstance(text, str) or not text.strip():
            raise AIProviderError("The AI provider returned an empty response.")

        return {
            "response": text.strip(),
            "provider": settings.ai_provider,
            "model": settings.ai_model,
        }

    async def stream(self, request) -> AsyncGenerator[str, None]:
        endpoint = self._endpoint()
        payload = self._payload(request)
        payload["stream"] = True
        emitted_content = False
        received_done = False
        received_finish_reason = False

        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(settings.ai_timeout_seconds)
            ) as client:
                for attempt in range(MAX_TRANSIENT_RETRIES + 1):
                    retry_delay = None
                    async with client.stream(
                        "POST", endpoint, headers=self._headers(), json=payload
                    ) as response:
                        if response.status_code >= 400:
                            body = await response.aread()
                            if (
                                response.status_code in RETRYABLE_STATUS_CODES
                                and attempt < MAX_TRANSIENT_RETRIES
                            ):
                                retry_delay = self._retry_delay(response, attempt)
                                logger.warning(
                                    "Retrying transient AI provider HTTP %d "
                                    "(attempt %d/%d) after %.2f seconds",
                                    response.status_code,
                                    attempt + 1,
                                    MAX_TRANSIENT_RETRIES,
                                    retry_delay,
                                )
                            else:
                                raise self._provider_error(
                                    response.status_code, body
                                )
                        else:
                            async for line in response.aiter_lines():
                                if not line.startswith("data:"):
                                    continue
                                data = line[5:].strip()
                                if not data:
                                    continue
                                if data == "[DONE]":
                                    received_done = True
                                    break
                                try:
                                    event = json.loads(data)
                                except (TypeError, ValueError):
                                    logger.warning("AI provider sent malformed SSE JSON")
                                    raise AIProviderError(
                                        "The AI provider returned an unexpected streaming response."
                                    ) from None

                                if not isinstance(event, dict):
                                    logger.warning("AI provider sent a non-object SSE event")
                                    raise AIProviderError(
                                        "The AI provider returned an unexpected streaming response."
                                    )
                                choices = event.get("choices")
                                if choices is None:
                                    continue
                                if not isinstance(choices, list):
                                    logger.warning(
                                        "AI provider sent an invalid choices field"
                                    )
                                    raise AIProviderError(
                                        "The AI provider returned an unexpected streaming response."
                                    )
                                if not choices:
                                    continue

                                choice = choices[0]
                                if not isinstance(choice, dict):
                                    logger.warning("AI provider sent an invalid choice")
                                    raise AIProviderError(
                                        "The AI provider returned an unexpected streaming response."
                                    )

                                delta = choice.get("delta")
                                if delta is not None and not isinstance(delta, dict):
                                    logger.warning("AI provider sent an invalid delta")
                                    raise AIProviderError(
                                        "The AI provider returned an unexpected streaming response."
                                    )
                                content = delta.get("content") if delta else None
                                finish_reason = choice.get("finish_reason")

                                if isinstance(content, str) and content:
                                    emitted_content = True
                                    yield content

                                if finish_reason is not None:
                                    received_finish_reason = True
                                    break
                            break
                    if retry_delay is not None:
                        await asyncio.sleep(retry_delay)
        except asyncio.CancelledError:
            raise
        except AIProviderError:
            raise
        except httpx.TimeoutException as exc:
            logger.exception("AI provider stream timed out")
            raise AIProviderError(
                "The AI provider timed out while generating a response."
            ) from exc
        except httpx.RequestError as exc:
            logger.exception("AI provider stream request failed")
            raise AIProviderError("Could not connect to the AI provider.") from exc

        if not received_done and not received_finish_reason:
            raise AIProviderError(
                "The AI provider closed the stream before completing the response."
            )
        if not emitted_content:
            raise AIProviderError("The AI provider returned an empty response.")


ai_service = AIService()
