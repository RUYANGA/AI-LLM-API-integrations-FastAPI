# AI-LLM-API-integrations-FastAPI

A small FastAPI service that answers questions with an LLM through Groq's OpenAI-compatible API.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env   # then put your Groq API key in .env
```

