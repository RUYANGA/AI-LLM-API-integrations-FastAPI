"""Error handling for the realtime WebSocket chat and the REST endpoints."""

from collections.abc import AsyncIterator

import httpx2
import openai
import pytest
from fastapi.testclient import TestClient

from app.core.errors import classify_provider_error
from app.main import app
from app.services.llm import get_llm_service

REQUEST = httpx2.Request("POST", "http://provider.test/v1/responses")


def status_error(cls: type[openai.APIStatusError], status: int, headers: dict | None = None) -> openai.APIStatusError:
    return cls("boom", response=httpx2.Response(status, request=REQUEST, headers=headers), body=None)


class FailingLLM:
    """Streams `before` chunks, then raises `error`."""

    model = "fake-model"

    def __init__(self, error: Exception, before: int = 0) -> None:
        self.error, self.before = error, before
        self.closed = False

    async def ask_conversation_stream(self, messages: list[dict[str, str]]) -> AsyncIterator[str]:
        try:
            for i in range(self.before):
                yield f"part{i} "
            raise self.error
        finally:
            self.closed = True

    async def ask_stream(self, message: str) -> AsyncIterator[str]:
        raise self.error
        yield ""  # pragma: no cover - makes this an async generator


@pytest.fixture
def use_llm():
    def install(llm):
        app.dependency_overrides[get_llm_service] = lambda: llm
        return llm

    previous = app.dependency_overrides.get(get_llm_service)
    yield install
    if previous:
        app.dependency_overrides[get_llm_service] = previous
    else:
        app.dependency_overrides.pop(get_llm_service, None)


client = TestClient(app)


def ask(ws, text: str = "hi") -> list[dict]:
    """Send a message and collect frames until done/error."""
    ws.send_json({"type": "message", "content": text})
    frames = []
    while not frames or frames[-1]["type"] not in ("done", "error"):
        frames.append(ws.receive_json())
    return frames


# --- classification ---------------------------------------------------------


@pytest.mark.parametrize(
    ("error", "code", "status", "retryable"),
    [
        (openai.APITimeoutError(request=REQUEST), "timeout", 504, True),
        (openai.APIConnectionError(request=REQUEST), "provider_unavailable", 503, True),
        (status_error(openai.RateLimitError, 429), "rate_limited", 429, True),
        (status_error(openai.AuthenticationError, 401), "provider_auth", 502, False),
        (status_error(openai.BadRequestError, 400), "provider_rejected", 502, False),
        (status_error(openai.InternalServerError, 500), "provider_error", 502, True),
    ],
)
def test_classify_provider_error(error, code, status, retryable) -> None:
    info = classify_provider_error(error)
    assert (info.code, info.status_code, info.retryable) == (code, status, retryable)


def test_rate_limit_retry_after() -> None:
    error = status_error(openai.RateLimitError, 429, {"retry-after": "12"})
    assert classify_provider_error(error).retry_after == 12.0


@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        ({"retry-after-ms": "1500", "retry-after": "9"}, 1.5),  # ms wins, like the SDK
        ({"retry-after-ms": "0", "retry-after": "9"}, 9.0),  # non-positive ms is ignored
        ({"retry-after": "soon"}, None),  # HTTP-date or junk: not a number of seconds
        ({}, None),
    ],
)
def test_rate_limit_retry_after_headers(headers, expected) -> None:
    error = status_error(openai.RateLimitError, 429, headers)
    assert classify_provider_error(error).retry_after == expected


# --- WebSocket ----------------------------------------------------------------


def test_ws_rate_limit_mid_answer_is_reported_and_connection_survives(use_llm) -> None:
    llm = use_llm(FailingLLM(status_error(openai.RateLimitError, 429, {"retry-after": "7"}), before=2))
    with client.websocket_connect("/api/v1/chat/ws") as ws:
        frames = ask(ws)
        assert [f["type"] for f in frames] == ["start", "delta", "delta", "error"]
        assert frames[-1] == {
            "type": "error",
            "code": "rate_limited",
            "detail": "AI provider rate limit reached. Try again later.",
            "retryable": True,
            "retry_after": 7.0,
            "interrupted": True,
        }
        # connection is still usable
        ws.send_json({"type": "reset"})
        assert ws.receive_json() == {"type": "reset"}
    assert llm.closed


def test_ws_failed_question_is_not_kept_in_history(use_llm) -> None:
    seen: list[int] = []

    class FlakyLLM:
        calls = 0

        async def ask_conversation_stream(self, messages):
            seen.append(len(messages))
            FlakyLLM.calls += 1
            if FlakyLLM.calls == 1:
                raise openai.APIConnectionError(request=REQUEST)
            yield "ok"

    use_llm(FlakyLLM())
    with client.websocket_connect("/api/v1/chat/ws") as ws:
        assert ask(ws)[-1]["code"] == "provider_unavailable"
        assert ask(ws)[-1] == {"type": "done", "content": "ok"}
    assert seen == [1, 1]  # the failed question was dropped


def test_ws_unexpected_error_is_reported_not_crashing(use_llm) -> None:
    use_llm(FailingLLM(RuntimeError("bug")))
    with client.websocket_connect("/api/v1/chat/ws") as ws:
        error = ask(ws)[-1]
        assert error["code"] == "internal_error"
        assert "bug" not in error["detail"]  # internal details are never leaked
        ws.send_json({"type": "reset"})
        assert ws.receive_json() == {"type": "reset"}


def test_ws_binary_frame_is_rejected_politely() -> None:
    with client.websocket_connect("/api/v1/chat/ws") as ws:
        ws.send_bytes(b"\x00\x01")
        assert ws.receive_json()["code"] == "invalid_json"


@pytest.mark.parametrize(
    ("payload", "code"),
    [
        ([1, 2], "invalid_message"),
        ({"type": "dance"}, "invalid_message"),
        ({"type": "message", "content": 5}, "invalid_message"),
        ({"type": "message", "content": "x" * 8001}, "message_too_long"),
    ],
)
def test_ws_invalid_messages(payload, code) -> None:
    with client.websocket_connect("/api/v1/chat/ws") as ws:
        ws.send_json(payload)
        error = ws.receive_json()
        assert (error["code"], error["interrupted"], error["retryable"]) == (code, False, False)


# --- REST -----------------------------------------------------------------------


def test_rest_rate_limit_sets_retry_after_header(use_llm) -> None:
    use_llm(FailingLLM(status_error(openai.RateLimitError, 429, {"retry-after": "3"})))
    r = client.post("/api/v1/chat/stream", json={"message": "hi"})
    assert r.status_code == 429
    assert r.headers["retry-after"] == "3"
    assert r.json()["code"] == "rate_limited"


def test_rest_error_mid_stream_ends_with_error_line(use_llm) -> None:
    class MidStreamFail(FailingLLM):
        async def ask_stream(self, message: str) -> AsyncIterator[str]:
            yield "partial "
            raise openai.APIConnectionError(request=REQUEST)

    use_llm(MidStreamFail(RuntimeError()))
    r = client.post("/api/v1/chat/stream", json={"message": "hi"})
    assert r.status_code == 200
    assert r.text == "partial \n\n[Error: Could not reach the AI provider.]"
