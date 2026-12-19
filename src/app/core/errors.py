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
