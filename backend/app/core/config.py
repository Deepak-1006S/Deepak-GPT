import os
from pathlib import Path

from dotenv import load_dotenv


ENV_PATH = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(ENV_PATH)


class Settings:
    app_name: str = "Deepak GPT"
    app_env: str = os.getenv("APP_ENV", "production").strip().lower()
    cors_origins: list[str] = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173",
        ).split(",")
        if origin.strip()
    ]
    ai_provider: str = os.getenv("AI_PROVIDER", "").strip().lower()
    ai_model: str = os.getenv("AI_MODEL", "").strip()
    ai_api_key: str = os.getenv("AI_API_KEY", "").strip()
    ai_base_url: str = os.getenv("AI_BASE_URL", "").strip().rstrip("/")
    ai_timeout_seconds: float = float(os.getenv("AI_TIMEOUT_SECONDS", "60"))
    max_message_chars: int = int(os.getenv("MAX_MESSAGE_CHARS", "10000"))

    @property
    def ai_provider_configured(self) -> bool:
        if not self.ai_provider or not self.ai_model or not self.ai_api_key:
            return False
        if self.ai_provider == "openai":
            return True
        return self.ai_provider in {"compatible", "gemini"} and bool(
            self.ai_base_url
        )


settings = Settings()
