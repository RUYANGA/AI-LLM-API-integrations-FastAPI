import logging

from app.core.logging import LOG_FILE_NAME, setup_logging


def test_logs_are_written_to_file_and_rotate(tmp_path) -> None:
    log_dir = tmp_path / "logs"
    setup_logging("INFO", "WARNING", log_dir, max_size_mb=1, backup_count=2)
    logger = logging.getLogger("app.test")

    logger.info("hello file")
    log_file = log_dir / LOG_FILE_NAME
    assert "INFO     app.test: hello file" in log_file.read_text()

    for _ in range(3000):  # ~1.2 MB, enough to rotate once
        logger.info("x" * 400)
    assert (log_dir / f"{LOG_FILE_NAME}.1").exists()
    assert not (log_dir / f"{LOG_FILE_NAME}.3").exists()  # only backup_count old files are kept


def test_setup_twice_does_not_duplicate_lines(tmp_path) -> None:
    setup_logging("INFO", "WARNING", tmp_path, 1, 1)
    setup_logging("INFO", "WARNING", tmp_path, 1, 1)
    logging.getLogger("app.test").info("once")
    assert (tmp_path / LOG_FILE_NAME).read_text().count("once") == 1
