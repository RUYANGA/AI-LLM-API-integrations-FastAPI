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
