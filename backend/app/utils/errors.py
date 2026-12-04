class AppError(Exception):
    status_code = 500
    code = "internal_error"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class AIConfigurationError(AppError):
    status_code = 503
    code = "ai_not_configured"


class AIProviderError(AppError):
    status_code = 502
    code = "ai_provider_error"
