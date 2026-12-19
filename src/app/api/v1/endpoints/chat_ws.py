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


@router.websocket("/ws")
async def chat_websocket(
    websocket: WebSocket,
    llm: Annotated[LLMService, Depends(get_llm_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    await websocket.accept()
    client = f"{websocket.client.host}:{websocket.client.port}" if websocket.client else "unknown"
    logger.info("WebSocket chat connected: %s", client)
    history: list[dict[str, str]] = []

    try:
        while True:
            try:
                data = await _receive(websocket)
            except ClientError as exc:
                await _send_error(websocket, exc.info)
                continue

            if data["type"] == "reset":
                history.clear()
                await websocket.send_json({"type": "reset"})
                continue

            history.append({"role": "user", "content": data["content"]})
            # Keep only the most recent messages so requests stay within the model's limits.
            context = history[-settings.max_history_messages :]

            await websocket.send_json({"type": "start"})
            try:
                answer = await _stream_answer(websocket, llm, context)
            except WebSocketDisconnect:
                raise
            except openai.APIError as exc:
                info = classify_provider_error(exc)
                log = logger.error if not info.retryable else logger.warning
                log("AI provider error in WebSocket chat (%s): %s", info.code, exc)
                history.pop()  # don't keep a question that got no answer
                await _send_error(websocket, info, interrupted=True)
                continue
            except Exception:
                if websocket.application_state != WebSocketState.CONNECTED:
                    raise  # we can't talk to the client any more; let the outer handler clean up
                logger.exception("Unexpected error in WebSocket chat")
                history.pop()
                await _send_error(websocket, INTERNAL_ERROR, interrupted=True)
                continue

            history.append({"role": "assistant", "content": answer})
            del history[: -settings.max_history_messages]
            await websocket.send_json({"type": "done", "content": answer})

    except WebSocketDisconnect:
        logger.info("WebSocket chat disconnected: %s", client)
    except Exception:
        # Unexpected failure outside an answer (or while sending): log it and close cleanly.
        logger.exception("WebSocket chat failed")
        if websocket.application_state == WebSocketState.CONNECTED:
            await websocket.close(code=1011, reason="Internal server error")
