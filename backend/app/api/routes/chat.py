import asyncio
import json
import logging
from contextlib import aclosing

from fastapi import APIRouter
from fastapi import Request
from fastapi.responses import StreamingResponse

from app.core.config import settings
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.ai_service import ai_service
from app.utils.errors import AppError


router = APIRouter(tags=["chat"])
logger = logging.getLogger(__name__)


def sse_event(event: str, payload: dict[str, str]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload)}\n\n"


@router.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    result = await ai_service.generate(request)
    return ChatResponse(**result)


@router.post("/api/chat/stream")
async def chat_stream(payload: ChatRequest, request: Request) -> StreamingResponse:
    ai_service._endpoint()

    async def events():
        yield sse_event(
            "meta",
            {"provider": settings.ai_provider, "model": settings.ai_model},
        )
        try:
            async with aclosing(ai_service.stream(payload)) as provider_stream:
                async for delta in provider_stream:
                    if await request.is_disconnected():
                        break
                    yield sse_event("delta", {"content": delta})
                else:
                    yield sse_event("done", {"status": "complete"})
        except asyncio.CancelledError:
            raise
        except AppError as exc:
            logger.warning("AI stream failed (%s): %s", exc.code, exc.message)
            yield sse_event("error", {"code": exc.code, "message": exc.message})
        except Exception as exc:
            logger.error(
                "Unexpected error while streaming AI response (%s)",
                type(exc).__name__,
            )
            yield sse_event(
                "error",
                {
                    "code": "internal_error",
                    "message": "An unexpected streaming error occurred. Try again shortly.",
                },
            )

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )
