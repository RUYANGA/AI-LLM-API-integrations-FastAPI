from collections.abc import AsyncIterator

from fastapi.testclient import TestClient

from app.main import app
from app.services.llm import get_llm_service


class FakeLLM:
    model = "fake-model"

    async def ask_stream(self, message: str) -> AsyncIterator[str]:
        for part in ("echo", ": ", message):
            yield part


app.dependency_overrides[get_llm_service] = lambda: FakeLLM()
client = TestClient(app)


def test_health() -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_chat_stream() -> None:
    r = client.post("/api/v1/chat/stream", json={"message": "hi"})
    assert r.status_code == 200
    assert r.text == "echo: hi"


def test_chat_rejects_empty_message() -> None:
    assert client.post("/api/v1/chat/stream", json={"message": ""}).status_code == 422
