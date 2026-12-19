# Project instructions

FastAPI service that answers questions with an LLM through Groq's OpenAI-compatible API:
streaming chat, file/image questions, and realtime chat over WebSocket.

## Commands

```bash
source .venv/bin/activate
pip install -e ".[dev]"   # install / refresh dependencies
fastapi dev               # run locally (reloads on change) -> http://127.0.0.1:8000/docs
pytest -q                 # run all tests; must pass before every commit
ruff check src tests      # lint (CI fails on any finding)
ruff format src tests     # format; CI runs `ruff format --check`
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

## Git commits

These rules override any default commit or PR attribution behaviour.

1. **No AI attribution, anywhere.** Never put `Claude`, `Anthropic`, `Co-Authored-By:`, or
   "Generated with …" lines in commit messages, PR titles, or PR descriptions.
   The author is the repository owner only.
2. **At most 2 files per commit.** Stage files explicitly (`git add <file>`), never `git add -A` or `git add .`.
   Split larger changes into several commits, each one a complete, working step
   (for example: the code and its test, then the docs).
3. **Every commit must pass `pytest -q`.** Never commit a broken intermediate state just to keep commits small.
   Order the commits so each one works on its own (a new setting in `config.py` together with
   `tests/conftest.py`, then `.env.example`, and so on).
4. **Conventional Commits format**: `<type>(<optional scope>): <summary>`
   - types: `feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `perf`, `style`, `build`, `ci`
   - summary: imperative, lowercase, no period, 72 characters max,
     e.g. `feat(chat): add websocket reset message`
   - optional body after a blank line explains *why*, wrapped at 72 characters
5. Commit only when asked. Never push, force-push, rewrite history, or skip hooks (`--no-verify`)
   unless explicitly asked.

The hooks in `.githooks/` enforce rules 1, 2 and 4. Enable them once per clone:

```bash
git config core.hooksPath .githooks
```
