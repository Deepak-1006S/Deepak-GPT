from fastapi import APIRouter, Request

from app.schemas.code_execution import CodeExecutionRequest, CodeExecutionResponse
from app.services.code_execution_service import (
    code_execution_service,
    execution_rate_limiter,
)


router = APIRouter(tags=["code execution"])


@router.post(
    "/api/code/execute",
    response_model=CodeExecutionResponse,
    responses={
        422: {"description": "Invalid source or unsupported language"},
        429: {"description": "Execution rate limit reached"},
        503: {"description": "Judge0 is unavailable"},
        504: {"description": "Execution could not finish within the wait limit"},
    },
)
async def execute_code(
    payload: CodeExecutionRequest, request: Request
) -> CodeExecutionResponse:
    client_key = request.client.host if request.client else "unknown"
    execution_rate_limiter.check(client_key)
    return await code_execution_service.execute(payload)
