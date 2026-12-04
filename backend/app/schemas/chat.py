from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.core.config import settings


ChatMode = Literal["generate", "debug", "explain", "optimize", "convert"]


class ConversationTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=settings.max_message_chars)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=settings.max_message_chars)
    language: str = Field(default="Python", min_length=1, max_length=50)
    mode: ChatMode = "generate"
    history: list[ConversationTurn] = Field(default_factory=list, max_length=40)

    @field_validator("message")
    @classmethod
    def message_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message cannot be empty")
        return value.strip()


class ChatResponse(BaseModel):
    response: str
    provider: str
    model: str


class HealthResponse(BaseModel):
    status: str
    backend: str
    ai_provider_configured: bool
    provider: str | None = None
    model: str | None = None
