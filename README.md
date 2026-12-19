# AI-LLM-API-integrations-FastAPI

[![CI](https://github.com/RUYANGA/AI-LLM-API-integrations-FastAPI/actions/workflows/ci.yml/badge.svg)](https://github.com/RUYANGA/AI-LLM-API-integrations-FastAPI/actions/workflows/ci.yml)

A small FastAPI service that answers questions with an LLM through Groq's OpenAI-compatible API.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env   # then put your Groq API key in .env
```

## Run

```bash
fastapi dev
```

Interactive docs: http://127.0.0.1:8000/docs

## Endpoints

| Method | Path                  | Description                          |
|--------|-----------------------|--------------------------------------|
| GET    | `/health`             | Health check                         |
| POST   | `/api/v1/chat/stream` | Answer streamed as plain text        |
| POST   | `/api/v1/chat/file/stream` | Upload an image or document + question, answer streamed |
| WS     | `/api/v1/chat/ws`     | Realtime chat over WebSocket, remembers the conversation |
| GET    | `/chat`               | Browser page for trying the WebSocket chat |

Request body:

```json
{ "message": "How do I check if a Python object is an instance of a class?" }
```

Streaming from the terminal:

```bash
curl -N -X POST http://127.0.0.1:8000/api/v1/chat/stream \
  -H "Content-Type: application/json" \
  -d '{"message": "What is a Python decorator?"}'
```

Asking about a file (multipart form; `message` is optional):

```bash
curl -N -X POST http://127.0.0.1:8000/api/v1/chat/file/stream \
  -F "file=@report.pdf" \
  -F "message=What are the key points?"
```

Supported files:

- Images (`.jpg`, `.jpeg`, `.png`, `.webp`, `.gif`), sent to `VISION_MODEL`, up to `MAX_IMAGE_SIZE_MB`
- Documents (`.pdf`, `.docx`, `.xlsx`, `.pptx`, `.csv`, `.txt`, `.md`, `.json`): text is extracted and sent to `LLM_MODEL`,
  up to `MAX_DOCUMENT_SIZE_MB`; only the first `MAX_DOCUMENT_CHARS` characters are used

Not supported: old `.doc` / `.xls` / `.ppt` formats and scanned PDFs (no text layer).

## Realtime chat (WebSocket)

Open http://127.0.0.1:8000/chat for a ready-made test page (Swagger cannot test WebSockets).

Connect to `ws://127.0.0.1:8000/api/v1/chat/ws` and exchange JSON messages:

| Direction | Message | Meaning |
|-----------|---------|---------|
| client → server | `{"type": "message", "content": "Hi"}` | Ask something |
| client → server | `{"type": "reset"}` | Forget the conversation |
| server → client | `{"type": "start"}` | An answer is starting |
| server → client | `{"type": "delta", "content": "..."}` | Next piece of the answer |
| server → client | `{"type": "done", "content": "..."}` | Answer finished (full text) |
| server → client | `{"type": "reset"}` | Conversation cleared |
| server → client | `{"type": "error", "detail": "..."}` | Problem; the connection stays open |

Error messages look like:

```json
{"type": "error", "code": "rate_limited", "detail": "AI provider rate limit reached. Try again later.",
 "retryable": true, "retry_after": 7.0, "interrupted": true}
```

- `code`: `invalid_json`, `invalid_message`, `message_too_long`, `timeout`, `provider_unavailable`,
  `rate_limited`, `provider_auth`, `provider_rejected`, `provider_error`, `internal_error`
- `retryable`: whether sending the message again can work; `retry_after`: seconds to wait, when known
- `interrupted`: an answer had started; discard its partial text

The REST endpoints return the same `code` / `detail` / `retryable` fields with a matching HTTP status
(429 with a `Retry-After` header, 502, 503, 504). If the provider fails after an answer has started streaming,
the text ends with an `[Error: ...]` line.

The conversation lives as long as the connection. Only the last `MAX_HISTORY_MESSAGES` messages are sent to the model.

## Logging

Uses Python's standard `logging` module, configured from `.env`:

- `LOG_LEVEL` (default `INFO`): this app's messages, e.g. WebSocket connects and AI provider errors
- `LLM_SDK_LOG_LEVEL` (default `WARNING`): the OpenAI SDK and its HTTP client. Set `DEBUG` to see every
  request to the provider, retries, and the provider's `request_id`. Debug logs can include users' messages,
  so don't leave it on in production.

Logs are also written to `logs/app.log` (folder set by `LOG_DIR`), including the server's request log.
When the file reaches `LOG_MAX_SIZE_MB` it is renamed `app.log.1`, `app.log.2`, … and only
`LOG_BACKUP_COUNT` old files are kept. The `logs/` folder is ignored by git.

## Tests

```bash
pytest
```

## Continuous integration

GitHub Actions runs on every push to `main` and every pull request:

- **CI** (`.github/workflows/ci.yml`): `ruff check`, `ruff format --check`, and `pytest` on Python 3.12 and 3.13
- **Commit rules** (`.github/workflows/commit-rules.yml`): every commit in a pull request changes at most
  2 files and has a Conventional Commits message (same checks as the local hooks in `.githooks/`)

Run the same checks locally before pushing:

```bash
ruff check src tests && ruff format --check src tests && pytest -q
```

## Project structure

```
pyproject.toml               # Dependencies and tool config
src/app/
├── main.py                  # App factory, error handlers, /health
├── core/config.py           # Settings loaded from .env
├── core/errors.py           # Provider errors -> error codes
├── core/logging.py          # Logging setup
├── api/v1/router.py         # Collects v1 routes
├── api/v1/endpoints/chat.py # /chat endpoints
├── api/v1/endpoints/chat_ws.py # /chat/ws WebSocket
├── static/chat.html         # WebSocket test page
├── schemas/chat.py          # Request/response models
├── services/documents.py    # Text extraction from uploaded files
└── services/llm.py          # LLM client wrapper
tests/
├── conftest.py
├── test_chat.py
└── test_documents.py
```
