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
