"""Turn AI-provider exceptions into clear, client-safe error information.

Used by both the HTTP exception handlers and the WebSocket chat so every client
gets the same error codes.
"""

from dataclasses import asdict, dataclass

import openai


@dataclass(frozen=True)
class ErrorInfo:
    code: str  # machine-readable, e.g. "rate_limited"
    detail: str  # human-readable, safe to show to users
    status_code: int  # HTTP status for the REST endpoints
    retryable: bool  # whether trying again later can succeed
    retry_after: float | None = None  # seconds to wait, when the provider says

    def to_dict(self) -> dict:
        data = asdict(self)
        data.pop("status_code")
        return data


def _retry_after(exc: openai.APIStatusError) -> float | None:
    """Seconds to wait before retrying, if the provider said. Checks retry-after-ms first, like the SDK."""
    headers = exc.response.headers
    for name, scale in (("retry-after-ms", 1000), ("retry-after", 1)):
        try:
            seconds = float(headers[name]) / scale
        except (KeyError, ValueError):
            continue
        if seconds > 0:
            return seconds
    return None


def classify_provider_error(exc: openai.APIError) -> ErrorInfo:
    if isinstance(exc, openai.APITimeoutError):
        return ErrorInfo("timeout", "The AI provider took too long to answer.", 504, retryable=True)
    if isinstance(exc, openai.APIConnectionError):
        return ErrorInfo("provider_unavailable", "Could not reach the AI provider.", 503, retryable=True)
    if isinstance(exc, openai.RateLimitError):
        return ErrorInfo(
            "rate_limited",
            "AI provider rate limit reached. Try again later.",
            429,
            retryable=True,
            retry_after=_retry_after(exc),
        )
    if isinstance(exc, (openai.AuthenticationError, openai.PermissionDeniedError)):
        # Server misconfiguration (bad or missing API key): the user can't fix it by retrying.
        return ErrorInfo("provider_auth", "The AI service is not configured correctly.", 502, retryable=False)
    if isinstance(exc, (openai.BadRequestError, openai.UnprocessableEntityError)):
        return ErrorInfo("provider_rejected", "The AI provider rejected the request.", 502, retryable=False)
    if isinstance(exc, openai.InternalServerError):
        return ErrorInfo("provider_error", "The AI provider had an internal error.", 502, retryable=True)
    return ErrorInfo("provider_error", "The AI provider returned an error.", 502, retryable=True)


INTERNAL_ERROR = ErrorInfo("internal_error", "Something went wrong on the server.", 500, retryable=True)
