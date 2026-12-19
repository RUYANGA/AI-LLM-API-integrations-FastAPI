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

    async def ask_image_stream(self, message: str, image: bytes, content_type: str) -> AsyncIterator[str]:
        data_url = f"data:{content_type};base64,{base64.b64encode(image).decode()}"
        content = [
            {"type": "input_text", "text": message},
            {"type": "input_image", "image_url": data_url},
        ]
        async for chunk in self._stream(self.vision_model, [{"role": "user", "content": content}]):
            yield chunk

    async def ask_document_stream(self, message: str, filename: str, text: str, max_chars: int) -> AsyncIterator[str]:
        note = ""
        if len(text) > max_chars:
            text = text[:max_chars]
            note = f"\n(Only the first {max_chars} characters of the document are included.)"
        prompt = f'Document "{filename}":\n<document>\n{text}\n</document>{note}\n\nQuestion: {message}'
        async for chunk in self._stream(self.model, prompt):
            yield chunk

    async def ask_conversation_stream(self, messages: list[dict[str, str]]) -> AsyncIterator[str]:
        """Stream an answer to the last user message, with earlier messages as context.

        `messages` is a list like [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}].
        """
        async for chunk in self._stream(self.model, messages):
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


@lru_cache
def get_llm_service() -> LLMService:
    settings = get_settings()
    client = AsyncOpenAI(
        api_key=settings.groq_api_key,
        base_url=settings.groq_base_url,
        timeout=settings.llm_timeout_seconds,
        max_retries=settings.llm_max_retries,  # retries happen before streaming starts, never mid-answer
    )
    return LLMService(client, settings.llm_model, settings.vision_model, settings.system_instructions)
