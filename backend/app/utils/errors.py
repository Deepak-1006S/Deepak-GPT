class AppError(Exception):
    status_code = 500
    code = "internal_error"

    def __init__(self, message: str, headers: dict[str, str] | None = None):
        super().__init__(message)
        self.message = message
        self.headers = headers or {}


class AIConfigurationError(AppError):
    status_code = 503
    code = "ai_not_configured"


class AIProviderError(AppError):
    status_code = 502
    code = "ai_provider_error"


class CodeExecutionUnavailableError(AppError):
    status_code = 503
    code = "code_execution_unavailable"


class CodeExecutionUnsupportedLanguageError(AppError):
    status_code = 422
    code = "unsupported_execution_language"


class CodeExecutionRateLimitError(AppError):
    status_code = 429
    code = "code_execution_rate_limited"
