import json
import logging

from ai_software_engineer.logging_config import JsonFormatter, configure_logging


def test_json_formatter_renders_message_and_level() -> None:
    record = logging.LogRecord(
        name="test.logger",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="repository registered",
        args=(),
        exc_info=None,
    )

    payload = json.loads(JsonFormatter().format(record))

    assert payload["level"] == "INFO"
    assert payload["logger"] == "test.logger"
    assert payload["message"] == "repository registered"
    assert "timestamp" in payload


def test_json_formatter_includes_extra_fields() -> None:
    record = logging.LogRecord(
        name="test.logger",
        level=logging.WARNING,
        pathname=__file__,
        lineno=1,
        msg="rejected path traversal attempt",
        args=(),
        exc_info=None,
    )
    record.requested_path = "../secret.txt"

    payload = json.loads(JsonFormatter().format(record))

    assert payload["requested_path"] == "../secret.txt"


def test_configure_logging_is_idempotent() -> None:
    root = logging.getLogger()
    original_handlers = list(root.handlers)
    try:
        root.handlers = []
        configure_logging()
        configure_logging()
        assert len(root.handlers) == 1
    finally:
        root.handlers = original_handlers
