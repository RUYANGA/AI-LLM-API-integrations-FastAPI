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

