from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.core.config import settings


ChatMode = Literal["generate", "debug", "explain", "optimize", "convert"]
MAX_HISTORY_TURNS = 40


class ConversationTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=settings.max_message_chars)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=settings.max_message_chars)
    language: str = Field(default="Python", min_length=1, max_length=50)
    mode: ChatMode = "generate"
    history: list[ConversationTurn] = Field(
        default_factory=list, max_length=MAX_HISTORY_TURNS
    )

    @field_validator("history", mode="before")
    @classmethod
    def remove_blank_history_turns(cls, value: object) -> object:
        if not isinstance(value, list):
            return value
        return [
            turn
            for turn in value
            if not (
                isinstance(turn, dict)
                and turn.get("role") in {"user", "assistant"}
                and isinstance(turn.get("content"), str)
                and not turn["content"].strip()
            )
        ]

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
    max_message_chars: int
    max_history_turns: int
