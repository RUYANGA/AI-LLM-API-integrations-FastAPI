# AI-LLM-API-integrations-FastAPI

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

## Logging

Uses Python's standard `logging` module, configured from `.env`:

- `LOG_LEVEL` (default `INFO`): this app's messages, e.g. WebSocket connects and AI provider errors
- `LLM_SDK_LOG_LEVEL` (default `WARNING`): the OpenAI SDK and its HTTP client. Set `DEBUG` to see every
  request to the provider, retries, and the provider's `request_id`. Debug logs can include users' messages,
  so don't leave it on in production.

Logs are also written to `logs/app.log` (folder set by `LOG_DIR`), including the server's request log.
When the file reaches `LOG_MAX_SIZE_MB` it is renamed `app.log.1`, `app.log.2`, … and only
`LOG_BACKUP_COUNT` old files are kept. The `logs/` folder is ignored by git.

