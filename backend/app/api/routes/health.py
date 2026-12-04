from fastapi import APIRouter

from app.core.config import settings
from app.schemas.chat import MAX_HISTORY_TURNS, HealthResponse


router = APIRouter(tags=["health"])


@router.get("/api/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(
        status="online",
        backend="healthy",
        ai_provider_configured=settings.ai_provider_configured,
        provider=settings.ai_provider or None,
        model=settings.ai_model or None,
        max_message_chars=settings.max_message_chars,
        max_history_turns=MAX_HISTORY_TURNS,
    )
