import json
import logging

import pytest

from src.logger_config import JSONFormatter


def test_json_formatter_outputs_valid_json():
    formatter = JSONFormatter()

    record = logging.LogRecord(
        name="test_logger",
        level=logging.INFO,
        pathname=__file__,
        lineno=10,
        msg="Webhook processing started",
        args=(),
        exc_info=None
    )

    formatted = formatter.format(record)
    log_data = json.loads(formatted)

    assert log_data["message"] == "Webhook processing started"
    assert log_data["level"] == "INFO"
    assert log_data["logger"] == "test_logger"
    assert "timestamp" in log_data


def test_json_formatter_includes_event_metadata():
    formatter = JSONFormatter()

    record = logging.LogRecord(
        name="test_retry",
        level=logging.WARNING,
        pathname=__file__,
        lineno=20,
        msg="Transient delivery failure",
        args=(),
        exc_info=None
    )

    record.event_id = "OBS-1003"
    record.attempt_number = 2
    record.status_code = 503
    record.retry_reason = "Service unavailable"
    record.retry_delay = 2
    record.final_status = "retrying"

    log_data = json.loads(formatter.format(record))

    assert log_data["event_id"] == "OBS-1003"
    assert log_data["attempt_number"] == 2
    assert log_data["status_code"] == 503
    assert log_data["retry_reason"] == "Service unavailable"
    assert log_data["retry_delay"] == 2
    assert log_data["final_status"] == "retrying"


def test_json_formatter_omits_unavailable_metadata():
    formatter = JSONFormatter()

    record = logging.LogRecord(
        name="test_logger",
        level=logging.INFO,
        pathname=__file__,
        lineno=30,
        msg="Processing started",
        args=(),
        exc_info=None
    )

    log_data = json.loads(formatter.format(record))

    assert "event_id" not in log_data
    assert "attempt_number" not in log_data
    assert "final_status" not in log_data


def test_json_formatter_includes_exception_traceback():
    formatter = JSONFormatter()

    try:
        raise ValueError("Test exception")
    except ValueError:
        import sys
        exc_info = sys.exc_info()

    record = logging.LogRecord(
        name="test_logger",
        level=logging.ERROR,
        pathname=__file__,
        lineno=40,
        msg="Webhook processing failed",
        args=(),
        exc_info=exc_info
    )

    log_data = json.loads(formatter.format(record))

    assert "exception" in log_data
    assert "ValueError: Test exception" in log_data["exception"]
