import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.routes.chat import router as chat_router
from app.api.routes.code_execution import router as code_execution_router
from app.api.routes.health import router as health_router
from app.core.config import settings
from app.utils.errors import AppError


app = FastAPI(
    title="Deepak GPT",
    description="Personal AI coding assistant",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(chat_router)
app.include_router(code_execution_router)

logger = logging.getLogger(__name__)


@app.exception_handler(AppError)
async def app_error_handler(_request: Request, exc: AppError):
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "message": exc.message}},
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    errors = exc.errors()
    details = []
    fields = set()
    for error in errors:
        field = ".".join(str(part) for part in error["loc"])
        if error["loc"]:
            fields.add(str(error["loc"][-1]))
        error_type = error["type"]
        logger.warning(
            "Request validation failed: field=%s type=%s", field, error_type
        )
        details.append(
            {
                "field": field,
                "type": error_type,
                "message": error["msg"],
            }
        )

    error_content = {"code": "validation_error", "message": "Invalid request"}
    if request.url.path == "/api/code/execute":
        if "language" in fields:
            error_content["message"] = (
                "Unsupported language. Choose Python, JavaScript, C, C++, Java, or PHP."
            )
        elif "code" in fields:
            error_content["message"] = (
                "Code must be non-empty and within the configured source-size limit."
            )
        elif "stdin" in fields:
            error_content["message"] = (
                "Standard input must be text within the configured size limit."
            )
        else:
            error_content["message"] = "Invalid code execution request."
    if settings.app_env == "development":
        error_content["details"] = details
    return JSONResponse(
        status_code=422,
        content={"error": error_content},
    )
