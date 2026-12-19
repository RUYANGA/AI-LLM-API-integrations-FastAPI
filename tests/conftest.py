import os
import tempfile

# Placeholder settings so tests don't depend on a real .env.
# Real environment variables take priority over .env in pydantic-settings.
TEST_ENV = {
    "APP_NAME": "AI FastAPI (test)",
    "APP_VERSION": "0.0.0",
    "DEBUG": "false",
    "LOG_LEVEL": "WARNING",
    "LLM_SDK_LOG_LEVEL": "WARNING",
    "LOG_DIR": tempfile.mkdtemp(prefix="ai-fastapi-test-logs-"),  # keep test logs out of the project
    "LOG_MAX_SIZE_MB": "1",
    "LOG_BACKUP_COUNT": "1",
    "GROQ_API_KEY": "test-key",
    "GROQ_BASE_URL": "http://localhost",
    "LLM_MODEL": "fake-model",
    "LLM_TIMEOUT_SECONDS": "5",
    "LLM_MAX_RETRIES": "0",
    "VISION_MODEL": "fake-vision-model",
    "MAX_IMAGE_SIZE_MB": "1",
    "MAX_DOCUMENT_SIZE_MB": "1",
    "MAX_DOCUMENT_CHARS": "1000",
    "MAX_HISTORY_MESSAGES": "4",
    "SYSTEM_INSTRUCTIONS": "test",
}
for key, value in TEST_ENV.items():
    os.environ[key] = value
