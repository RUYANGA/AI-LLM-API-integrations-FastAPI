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


@router.post("/file/stream", summary="Upload an image or document, ask about it, and stream the answer")
async def chat_file_stream(
    llm: LLM,
    settings: AppSettings,
    file: Annotated[UploadFile, File(description=f"Supported: {', '.join(SUPPORTED_EXTENSIONS)}")],
    message: Annotated[str, Form(min_length=1, max_length=8000)] = "Summarize this file.",
) -> StreamingResponse:
    extension = file_extension(file.filename)
    is_image = extension in IMAGE_TYPES

    if not is_image and extension not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported file type. Allowed: {', '.join(SUPPORTED_EXTENSIONS)}.",
        )

    max_mb = settings.max_image_size_mb if is_image else settings.max_document_size_mb
    data = await file.read(max_mb * MB + 1)
    if len(data) > max_mb * MB:
        raise HTTPException(status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail=f"File is larger than {max_mb} MB.")
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File is empty.")

    if is_image:
        return await stream_response(llm.ask_image_stream(message, data, IMAGE_TYPES[extension]))

    try:
        text = await run_in_threadpool(extract_text, file.filename, data)
    except UnsupportedFileError as exc:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=str(exc)) from exc
    except EmptyDocumentError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc

    return await stream_response(
        llm.ask_document_stream(message, file.filename or "document", text, settings.max_document_chars)
    )
