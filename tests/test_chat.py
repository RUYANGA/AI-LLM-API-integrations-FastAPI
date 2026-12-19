from collections.abc import AsyncIterator

from fastapi.testclient import TestClient

from app.main import app
from app.services.llm import get_llm_service


class FakeLLM:
    model = "fake-model"

    async def ask_stream(self, message: str) -> AsyncIterator[str]:
        for part in ("echo", ": ", message):
            yield part

    async def ask_image_stream(self, message: str, image: bytes, content_type: str) -> AsyncIterator[str]:
        yield f"{content_type} {len(image)} bytes: {message}"

    async def ask_document_stream(self, message: str, filename: str, text: str, max_chars: int) -> AsyncIterator[str]:
        yield f"{filename}: {text} | {message}"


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


URL = "/api/v1/chat/file/stream"


def test_upload_image() -> None:
    r = client.post(URL, data={"message": "what is this?"}, files={"file": ("pic.png", b"fakepng", "image/png")})
    assert r.status_code == 200
    assert r.text == "image/png 7 bytes: what is this?"


def test_upload_text_document() -> None:
    r = client.post(URL, data={"message": "summarize"}, files={"file": ("notes.txt", b"hello world", "text/plain")})
    assert r.status_code == 200
    assert r.text == "notes.txt: hello world | summarize"


def test_upload_rejects_unsupported_type() -> None:
    r = client.post(URL, files={"file": ("app.exe", b"MZ", "application/octet-stream")})
    assert r.status_code == 415


def test_upload_rejects_too_large_image() -> None:
    big = b"0" * (1024 * 1024 + 1)  # MAX_IMAGE_SIZE_MB is 1 in tests
    r = client.post(URL, files={"file": ("big.png", big, "image/png")})
    assert r.status_code == 413


def test_upload_rejects_empty_document() -> None:
    r = client.post(URL, files={"file": ("blank.txt", b"   ", "text/plain")})
    assert r.status_code == 422


def test_upload_rejects_corrupt_document() -> None:
    r = client.post(URL, files={"file": ("broken.docx", b"not a real docx", "application/octet-stream")})
    assert r.status_code == 415



class ConversationLLM(FakeLLM):
    """Answers with how many messages it received, so tests can check the history."""

    async def ask_conversation_stream(self, messages: list[dict[str, str]]) -> AsyncIterator[str]:
        yield f"seen {len(messages)}: "
        yield messages[-1]["content"]


def test_websocket_chat_streams_and_remembers() -> None:
    app.dependency_overrides[get_llm_service] = lambda: ConversationLLM()
    try:
        with client.websocket_connect("/api/v1/chat/ws") as ws:
            ws.send_json({"type": "message", "content": "hi"})
            assert ws.receive_json() == {"type": "start"}
            assert ws.receive_json() == {"type": "delta", "content": "seen 1: "}
            assert ws.receive_json() == {"type": "delta", "content": "hi"}
            assert ws.receive_json() == {"type": "done", "content": "seen 1: hi"}

            ws.send_json({"type": "message", "content": "again"})
            frames = [ws.receive_json() for _ in range(4)]
            assert frames[-1] == {"type": "done", "content": "seen 3: again"}  # user, assistant, user

            ws.send_json({"type": "reset"})
            assert ws.receive_json() == {"type": "reset"}
            ws.send_json({"type": "message", "content": "fresh"})
            frames = [ws.receive_json() for _ in range(4)]
            assert frames[-1]["content"] == "seen 1: fresh"
    finally:
        app.dependency_overrides[get_llm_service] = lambda: FakeLLM()


def test_websocket_history_is_limited() -> None:
    app.dependency_overrides[get_llm_service] = lambda: ConversationLLM()
    try:
        with client.websocket_connect("/api/v1/chat/ws") as ws:
            for i in range(5):  # MAX_HISTORY_MESSAGES is 4 in tests
                ws.send_json({"type": "message", "content": str(i)})
                frames = [ws.receive_json() for _ in range(4)]
            assert frames[-1]["content"] == "seen 4: 4"
    finally:
        app.dependency_overrides[get_llm_service] = lambda: FakeLLM()


def test_websocket_rejects_bad_messages() -> None:
    with client.websocket_connect("/api/v1/chat/ws") as ws:
        ws.send_text("not json")
        assert ws.receive_json()["type"] == "error"
        ws.send_json({"type": "dance"})
        assert ws.receive_json()["type"] == "error"
        ws.send_json({"type": "message", "content": "   "})
        assert ws.receive_json()["type"] == "error"


def test_chat_page() -> None:
    r = client.get("/chat")
    assert r.status_code == 200
    assert "/api/v1/chat/ws" in r.text
