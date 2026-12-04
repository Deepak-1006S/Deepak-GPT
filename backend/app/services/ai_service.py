import asyncio
import json
import logging
import math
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
    def _provider_error(self, status_code: int) -> AIProviderError:
        logger.warning("AI provider returned HTTP %d", status_code)

        if status_code == 404:
            return AIProviderError(
                "The AI provider returned HTTP 404. Verify AI_BASE_URL and that "
                "AI_MODEL is available to your provider account."
            )
        if status_code == 503:
            return AIProviderError(
                "The AI provider is temporarily unavailable (HTTP 503). Try again shortly."
            )
        if status_code == 429:
            return AIProviderError(
                "The AI provider rate limit was reached (HTTP 429). Try again shortly."
            )
        if status_code in {500, 502, 504}:
            return AIProviderError(
                f"The AI provider is experiencing an issue (HTTP {status_code}). "
                "Try again shortly."
            )
        return AIProviderError(
            f"The AI provider rejected the request (HTTP {status_code}). "
            "Check the provider and model configuration."
        )

    def _retry_delay(
        self, attempt: int, response: httpx.Response | None = None
    ) -> float:
        retry_after = response.headers.get("Retry-After") if response else None
        try:
            delay = float(retry_after) if retry_after else 2**attempt
        except ValueError:
            delay = 2**attempt
        if not math.isfinite(delay):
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
        elif settings.ai_provider in {"compatible", "gemini", "groq"}:
            if not settings.ai_base_url:
                raise AIConfigurationError(
                    "AI_BASE_URL is required for Gemini, Groq, or an OpenAI-compatible provider."
                )
            base_url = settings.ai_base_url
        else:
            raise AIConfigurationError(
                f"Unsupported AI_PROVIDER '{settings.ai_provider}'. "
                "Use 'openai', 'gemini', 'groq', or 'compatible'."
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
        endpoint = self._endpoint()
        response: httpx.Response | None = None
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(settings.ai_timeout_seconds)
        ) as client:
            for attempt in range(MAX_TRANSIENT_RETRIES + 1):
                try:
                    response = await client.post(
                        endpoint,
                        headers=self._headers(),
                        json=self._payload(request),
                    )
                except httpx.TimeoutException as exc:
                    if attempt >= MAX_TRANSIENT_RETRIES:
                        logger.warning("AI provider request timed out after retries")
                        raise AIProviderError(
                            "The AI provider timed out. Try again shortly."
                        ) from exc
                    delay = self._retry_delay(attempt)
                    logger.warning(
                        "Retrying AI provider timeout (attempt %d/%d) after %.2f seconds",
                        attempt + 1,
                        MAX_TRANSIENT_RETRIES,
                        delay,
                    )
                    await asyncio.sleep(delay)
                    continue
                except httpx.RequestError as exc:
                    if attempt >= MAX_TRANSIENT_RETRIES:
                        logger.warning("AI provider connection failed after retries")
                        raise AIProviderError(
                            "Could not connect to the AI provider. Try again shortly."
                        ) from exc
                    delay = self._retry_delay(attempt)
                    logger.warning(
                        "Retrying AI provider connection (attempt %d/%d) "
                        "after %.2f seconds",
                        attempt + 1,
                        MAX_TRANSIENT_RETRIES,
                        delay,
                    )
                    await asyncio.sleep(delay)
                    continue

                if response.status_code >= 400:
                    if (
                        response.status_code in RETRYABLE_STATUS_CODES
                        and attempt < MAX_TRANSIENT_RETRIES
                    ):
                        delay = self._retry_delay(attempt, response)
                        logger.warning(
                            "Retrying transient AI provider HTTP %d "
                            "(attempt %d/%d) after %.2f seconds",
                            response.status_code,
                            attempt + 1,
                            MAX_TRANSIENT_RETRIES,
                            delay,
                        )
                        await asyncio.sleep(delay)
                        continue
                    raise self._provider_error(response.status_code)
                break

        if response is None:
            raise AIProviderError("The AI provider could not complete the request.")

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
                    response_received = False
                    try:
                        async with client.stream(
                            "POST", endpoint, headers=self._headers(), json=payload
                        ) as response:
                            response_received = True
                            if response.status_code >= 400:
                                if (
                                    response.status_code in RETRYABLE_STATUS_CODES
                                    and attempt < MAX_TRANSIENT_RETRIES
                                ):
                                    retry_delay = self._retry_delay(attempt, response)
                                    logger.warning(
                                        "Retrying transient AI provider HTTP %d "
                                        "(attempt %d/%d) after %.2f seconds",
                                        response.status_code,
                                        attempt + 1,
                                        MAX_TRANSIENT_RETRIES,
                                        retry_delay,
                                    )
                                else:
                                    raise self._provider_error(response.status_code)
                            else:
                                # Do not retry after the provider has opened a response.
                                try:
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
                                            logger.warning(
                                                "AI provider sent malformed SSE JSON"
                                            )
                                            raise AIProviderError(
                                                "The AI provider returned an unexpected streaming response."
                                            ) from None

                                        if not isinstance(event, dict):
                                            logger.warning(
                                                "AI provider sent a non-object SSE event"
                                            )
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
                                            logger.warning(
                                                "AI provider sent an invalid choice"
                                            )
                                            raise AIProviderError(
                                                "The AI provider returned an unexpected streaming response."
                                            )

                                        delta = choice.get("delta")
                                        if delta is not None and not isinstance(delta, dict):
                                            logger.warning(
                                                "AI provider sent an invalid delta"
                                            )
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
                                except (httpx.TimeoutException, httpx.RequestError) as exc:
                                    logger.warning(
                                        "AI provider stream connection failed after response started"
                                    )
                                    if isinstance(exc, httpx.TimeoutException):
                                        raise AIProviderError(
                                            "The AI provider timed out while generating a response."
                                        ) from exc
                                    raise AIProviderError(
                                        "The AI provider connection closed while generating a response."
                                    ) from exc
                            if response.status_code < 400:
                                break
                    except asyncio.CancelledError:
                        raise
                    except (httpx.TimeoutException, httpx.RequestError) as exc:
                        if response_received or attempt >= MAX_TRANSIENT_RETRIES:
                            if isinstance(exc, httpx.TimeoutException):
                                logger.warning(
                                    "AI provider stream timed out before completion"
                                )
                                raise AIProviderError(
                                    "The AI provider timed out while generating a response."
                                ) from exc
                            logger.warning(
                                "AI provider stream connection failed before completion"
                            )
                            raise AIProviderError(
                                "Could not connect to the AI provider."
                            ) from exc
                        retry_delay = self._retry_delay(attempt)
                        logger.warning(
                            "Retrying AI provider stream connection "
                            "(attempt %d/%d) after %.2f seconds",
                            attempt + 1,
                            MAX_TRANSIENT_RETRIES,
                            retry_delay,
                        )
                    except AIProviderError:
                        raise

                    if retry_delay is not None:
                        await asyncio.sleep(retry_delay)
        except asyncio.CancelledError:
            raise
        except AIProviderError:
            raise

        if not received_done and not received_finish_reason:
            raise AIProviderError(
                "The AI provider closed the stream before completing the response."
            )
        if not emitted_content:
            raise AIProviderError("The AI provider returned an empty response.")


ai_service = AIService()
