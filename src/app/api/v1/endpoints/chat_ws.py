"""Realtime chat over WebSocket.

Protocol (JSON text frames):

Client -> server
    {"type": "message", "content": "Hello!"}   ask something (the conversation is remembered)
    {"type": "reset"}                          forget the conversation

Server -> client
    {"type": "start"}                          an answer is starting
    {"type": "delta", "content": "Hel"}        a piece of the answer
    {"type": "done", "content": "Hello..."}    the answer is complete (full text)
    {"type": "reset"}                          conversation cleared
    {"type": "error", "code": "...", "detail": "...", "retryable": bool, "retry_after": float | null,
     "interrupted": bool}
        Something went wrong; the connection stays open.
        `interrupted` is true when an answer had started: discard its partial text.
        `retry_after` is how many seconds to wait before retrying, when known.

Error codes: invalid_json, invalid_message, message_too_long, timeout, provider_unavailable,
rate_limited, provider_auth, provider_rejected, provider_error, internal_error.
"""

import logging
from contextlib import aclosing
from typing import Annotated, Any

import openai
from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketState

from app.core.config import Settings, get_settings
from app.core.errors import INTERNAL_ERROR, ErrorInfo, classify_provider_error
from app.services.llm import LLMService, get_llm_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])

MAX_MESSAGE_LENGTH = 8000


class ClientError(Exception):
    """A problem with what the client sent. Reported back; the connection stays open."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.info = ErrorInfo(code, detail, 400, retryable=False)


async def _send_error(websocket: WebSocket, info: ErrorInfo, interrupted: bool = False) -> None:
    await websocket.send_json({"type": "error", **info.to_dict(), "interrupted": interrupted})


async def _receive(websocket: WebSocket) -> dict[str, Any]:
    """Wait for the next client message and validate its shape."""
    try:
        data = await websocket.receive_json()
    except (ValueError, KeyError) as exc:  # bad JSON, or a binary frame
        raise ClientError("invalid_json", 'Send JSON text, e.g. {"type": "message", "content": "Hi"}.') from exc

    if not isinstance(data, dict) or data.get("type") not in ("message", "reset"):
        raise ClientError("invalid_message", 'Unknown message. "type" must be "message" or "reset".')

    if data["type"] == "message":
        content = data.get("content")
        if not isinstance(content, str) or not content.strip():
            raise ClientError("invalid_message", '"content" must be a non-empty string.')
        if len(content) > MAX_MESSAGE_LENGTH:
            raise ClientError("message_too_long", f"Message is longer than {MAX_MESSAGE_LENGTH} characters.")
    return data


async def _stream_answer(websocket: WebSocket, llm: LLMService, context: list[dict[str, str]]) -> str:
    """Send an answer piece by piece and return the full text."""
    parts: list[str] = []
    # aclosing() closes the provider stream right away if the client disconnects mid-answer.
    async with aclosing(llm.ask_conversation_stream(context)) as stream:
        async for chunk in stream:
            parts.append(chunk)
            await websocket.send_json({"type": "delta", "content": chunk})
    return "".join(parts)
