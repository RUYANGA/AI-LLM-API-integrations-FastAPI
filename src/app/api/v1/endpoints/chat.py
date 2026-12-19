import logging
from collections.abc import AsyncIterator
from typing import Annotated

import openai
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from app.core.config import Settings, get_settings
from app.core.errors import INTERNAL_ERROR, classify_provider_error
from app.schemas.chat import ChatRequest
from app.services.documents import (
    IMAGE_TYPES,
    SUPPORTED_EXTENSIONS,
    EmptyDocumentError,
    UnsupportedFileError,
    extract_text,
    file_extension,
)
from app.services.llm import LLMService, get_llm_service

router = APIRouter(prefix="/chat", tags=["chat"])

LLM = Annotated[LLMService, Depends(get_llm_service)]
AppSettings = Annotated[Settings, Depends(get_settings)]

logger = logging.getLogger(__name__)

TEXT_STREAM = "text/plain; charset=utf-8"
MB = 1024 * 1024


async def stream_response(chunks: AsyncIterator[str]) -> StreamingResponse:
    """Start the AI answer *before* sending the 200 response.

    Errors when connecting to the provider (rate limit, bad key, timeout...) therefore become
    proper HTTP errors via the app's exception handlers. Once text is flowing the status can't
    change any more, so a later failure ends the stream with an "[Error: ...]" line instead.
    """
    try:
        first = await anext(chunks)
    except StopAsyncIteration:
        first = ""

    async def body() -> AsyncIterator[str]:
        try:
            yield first
            async for chunk in chunks:
                yield chunk
        except openai.APIError as exc:
            info = classify_provider_error(exc)
            logger.warning("AI provider error mid-stream (%s): %s", info.code, exc)
            yield f"\n\n[Error: {info.detail}]"
        except Exception:
            logger.exception("Unexpected error mid-stream")
            yield f"\n\n[Error: {INTERNAL_ERROR.detail}]"
        finally:
            await chunks.aclose()

    return StreamingResponse(body(), media_type=TEXT_STREAM)


@router.post("/stream", summary="Ask a question and stream the answer as plain text")
async def chat_stream(request: ChatRequest, llm: LLM) -> StreamingResponse:
    return await stream_response(llm.ask_stream(request.message))
