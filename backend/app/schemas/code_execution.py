from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.config import settings


ExecutionLanguage = Literal["python", "javascript", "c", "cpp", "java", "php"]
LANGUAGE_ALIASES = {
    "python": "python",
    "py": "python",
    "javascript": "javascript",
    "js": "javascript",
    "node": "javascript",
    "nodejs": "javascript",
    "node.js": "javascript",
    "c": "c",
    "cpp": "cpp",
    "c++": "cpp",
    "cxx": "cpp",
    "java": "java",
    "php": "php",
}


class CodeExecutionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    language: ExecutionLanguage
    code: str = Field(
        min_length=1, max_length=settings.code_execution_max_source_bytes
    )
    stdin: str = Field(
        default="", max_length=settings.code_execution_max_stdin_bytes
    )

    @field_validator("language", mode="before")
    @classmethod
    def normalize_language(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        return LANGUAGE_ALIASES.get(value.strip().casefold(), value)

    @field_validator("code")
    @classmethod
    def validate_source_size(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Code must not be empty.")
        if len(value.encode("utf-8")) > settings.code_execution_max_source_bytes:
            raise ValueError("Code exceeds the configured source-size limit.")
        return value

    @field_validator("stdin")
    @classmethod
    def validate_stdin_size(cls, value: str) -> str:
        if len(value.encode("utf-8")) > settings.code_execution_max_stdin_bytes:
            raise ValueError("Standard input exceeds the configured size limit.")
        return value


class CodeExecutionResponse(BaseModel):
    status: Literal["queued", "running", "completed", "failed"]
    execution_status: str
    stdout: str | None = None
    stderr: str | None = None
    compile_output: str | None = None
    execution_time: str | None = None
    memory: float | None = None
    message: str | None = None
