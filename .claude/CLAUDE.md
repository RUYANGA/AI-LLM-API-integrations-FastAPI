# Project instructions

FastAPI service that answers questions with an LLM through Groq's OpenAI-compatible API:
streaming chat, file/image questions, and realtime chat over WebSocket.

## Commands

```bash
source .venv/bin/activate
pip install -e ".[dev]"   # install / refresh dependencies
fastapi dev               # run locally (reloads on change) -> http://127.0.0.1:8000/docs
pytest -q                 # run all tests; must pass before every commit
```

## Layout

- `src/app/main.py`: app factory, exception handlers, `/health`, `/chat` test page
- `src/app/core/`: `config.py` (settings), `errors.py` (provider error codes), `logging.py`
- `src/app/api/v1/endpoints/`: `chat.py` (REST streaming), `chat_ws.py` (WebSocket)
- `src/app/services/`: `llm.py` (AI calls), `documents.py` (text extraction from uploads)
- `src/app/schemas/`: request/response models
- `tests/`: pytest; `conftest.py` sets fake settings so tests never use the real `.env` or key

## Code rules

- Every setting comes from `.env` via `Settings` in `core/config.py`. No hard-coded defaults.
  When adding a setting, update `.env.example` and `tests/conftest.py` in the same change.
- Never read, print, or commit `.env` or its values. Never commit `logs/`.
- AI calls are async (`AsyncOpenAI`, `async for` over streams). Blocking work such as parsing files
  goes through `run_in_threadpool`.
- Provider errors are mapped in `core/errors.py`. REST and WebSocket must return the same error codes.
- Use `logging.getLogger(__name__)`, never `print`.
- Every new behaviour gets a test. Tests use fake LLM services and never call Groq.

