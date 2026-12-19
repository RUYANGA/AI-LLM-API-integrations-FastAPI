"""Logging setup with the standard library `logging` module.

Logs go to the console and to a rotating file, `<LOG_DIR>/app.log`:
when it reaches LOG_MAX_SIZE_MB it is renamed app.log.1 (then .2, ...) and a new one starts;
only LOG_BACKUP_COUNT old files are kept.

- LOG_LEVEL controls this app's own messages (loggers under `app.`) and the server's request log.
- LLM_SDK_LOG_LEVEL controls the OpenAI SDK and its HTTP client. At DEBUG they log every request
  to the AI provider, including retries. (The SDK's own OPENAI_LOG variable only works as a real
  environment variable, not from .env, so this setting replaces it.)
"""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOG_FORMAT = "%(asctime)s %(levelname)-8s %(name)s: %(message)s"
LOG_FILE_NAME = "app.log"
SDK_LOGGERS = ("openai", "httpx2", "httpx", "httpcore")
SERVER_LOGGERS = ("uvicorn.error", "uvicorn.access")  # already print to the console; we add the file

_HANDLER_MARK = "_ai_fastapi_handler"  # lets setup_logging run twice without duplicating handlers


def _mark(handler: logging.Handler) -> logging.Handler:
    setattr(handler, _HANDLER_MARK, True)
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    return handler


def _replace_handlers(logger: logging.Logger, handlers: list[logging.Handler]) -> None:
    for old in [h for h in logger.handlers if getattr(h, _HANDLER_MARK, False)]:
        logger.removeHandler(old)
        old.close()
    for handler in handlers:
        logger.addHandler(handler)


def setup_logging(level: str, sdk_level: str, log_dir: Path, max_size_mb: int, backup_count: int) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    console = _mark(logging.StreamHandler())
    log_file = _mark(
        RotatingFileHandler(
            log_dir / LOG_FILE_NAME,
            maxBytes=max_size_mb * 1024 * 1024,
            backupCount=backup_count,
            encoding="utf-8",
        )
    )

    app_logger = logging.getLogger("app")
    app_logger.setLevel(level)
    app_logger.propagate = False  # don't print twice if the root logger also has a handler
    _replace_handlers(app_logger, [console, log_file])

    for name in SDK_LOGGERS:
        sdk_logger = logging.getLogger(name)
        sdk_logger.setLevel(sdk_level)
        sdk_logger.propagate = False
        _replace_handlers(sdk_logger, [console, log_file])

    for name in SERVER_LOGGERS:
        _replace_handlers(logging.getLogger(name), [log_file])
