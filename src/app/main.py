import logging
import math
from pathlib import Path

import openai
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.errors import classify_provider_error
from app.core.logging import setup_logging

logger = logging.getLogger(__name__)

API_DESCRIPTION = """
## Realtime chat (WebSocket)

WebSocket endpoints can't be shown or tried in Swagger, so this one is described here.

**URL:** `ws://<host>/api/v1/chat/ws` · **Try it in the browser:** [/chat](/chat)

"""


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging(
        level=settings.log_level,
        sdk_level=settings.llm_sdk_log_level,
        log_dir=settings.log_dir,
        max_size_mb=settings.log_max_size_mb,
        backup_count=settings.log_backup_count,
    )
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
        description=API_DESCRIPTION,
    )

    app.include_router(api_router, prefix="/api/v1")

    @app.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.exception_handler(openai.APIError)
    async def provider_error_handler(_: Request, exc: openai.APIError) -> JSONResponse:
        info = classify_provider_error(exc)
        (logger.warning if info.retryable else logger.error)("AI provider error (%s): %s", info.code, exc)
        headers = {"Retry-After": str(math.ceil(info.retry_after))} if info.retry_after else None
        return JSONResponse(status_code=info.status_code, content=info.to_dict(), headers=headers)

    return app


app = create_app()
