import base64
from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Any

from openai import AsyncOpenAI

from app.core.config import get_settings


class LLMService:
    """Thin wrapper around an OpenAI-compatible API (Groq)."""

    def __init__(self, client: AsyncOpenAI, model: str, vision_model: str, instructions: str) -> None:
        self.client = client
        self.model = model
        self.vision_model = vision_model
        self.instructions = instructions

    async def ask_stream(self, message: str) -> AsyncIterator[str]:
        async for chunk in self._stream(self.model, message):
            yield chunk

    async def _stream(self, model: str, input: Any) -> AsyncIterator[str]:
        stream = await self.client.responses.create(
            model=model,
            instructions=self.instructions,
            input=input,
            stream=True,
        )
        async for event in stream:
            if event.type == "response.output_text.delta":
                yield event.delta
