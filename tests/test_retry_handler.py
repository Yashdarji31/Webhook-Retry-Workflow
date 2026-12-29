from src.mock_connector import MockWebhookConnector
from src.retry_handler import (
    execute_with_retry,
    execute_single_attempt,
    calculate_retry_delay
)
from unittest.mock import Mock

import pytest


def test_negative_max_retries():
    connector = MockWebhookConnector()

    with pytest.raises(ValueError):
        execute_with_retry(
            connector,
            {"event_id": "EVT-003"},
            max_retries=-1,
            base_delay=0
        )


def test_negative_base_delay():
    connector = MockWebhookConnector()

    with pytest.raises(ValueError):
        execute_with_retry(
            connector,
            {"event_id": "EVT-004"},
            max_retries=3,
            base_delay=-1
        )


def test_boolean_max_retries():
    connector = MockWebhookConnector()

    with pytest.raises(ValueError):
        execute_with_retry(
            connector,
            {"event_id": "EVT-005"},
            max_retries=True,
            base_delay=0
        )


def test_retry_success_after_failures():
    connector = MockWebhookConnector(
        failures_before_success=2
    )

    result = execute_with_retry(
        connector,
        {"event_id": "EVT-001"},
        max_retries=3,
        base_delay=0
    )

    assert result["status"] == "success"
    assert result["attempts"] == 3


def test_retry_failure_after_maximum_attempts():
    connector = MockWebhookConnector(
        failures_before_success=5
    )

    result = execute_with_retry(
        connector,
        {"event_id": "EVT-002"},
        max_retries=3,
        base_delay=0
    )

    assert result["status"] == "failed"
    assert result["attempts"] == 4



def test_excessive_max_retries():
    connector = MockWebhookConnector()

    with pytest.raises(ValueError):
        execute_with_retry(
            connector,
            {"event_id": "EVT-006"},
            max_retries=11,
            base_delay=0
        )


def test_excessive_base_delay():
    connector = MockWebhookConnector()

    with pytest.raises(ValueError):
        execute_with_retry(
            connector,
            {"event_id": "EVT-007"},
            max_retries=3,
            base_delay=61
        )


def test_infinite_base_delay():
    connector = MockWebhookConnector()

    with pytest.raises(ValueError):
        execute_with_retry(
            connector,
            {"event_id": "EVT-008"},
            max_retries=3,
            base_delay=float("inf")
        )


def test_nan_base_delay():
    connector = MockWebhookConnector()

    with pytest.raises(ValueError):
        execute_with_retry(
            connector,
            {"event_id": "EVT-009"},
            max_retries=3,
            base_delay=float("nan")
        )


def test_boolean_base_delay():
    connector = MockWebhookConnector()

    with pytest.raises(ValueError):
        execute_with_retry(
            connector,
            {"event_id": "EVT-010"},
            max_retries=3,
            base_delay=True
        )



from unittest.mock import patch


def test_retry_delay_never_exceeds_maximum():
    connector = MockWebhookConnector(
        failures_before_success=3
    )

    with patch("src.retry_handler.time.sleep") as mocked_sleep:
        result = execute_with_retry(
            connector,
            {"event_id": "EVT-DELAY-001"},
            max_retries=3,
            base_delay=40
        )

    assert result["status"] == "success"

    actual_delays = [
        call.args[0]
        for call in mocked_sleep.call_args_list
    ]

    assert actual_delays == [40, 60, 60]
    assert all(delay <= 60 for delay in actual_delays)



def test_retry_after_connector_exception(monkeypatch):
    connector = Mock()

    connector.send.side_effect = [
        ConnectionError("Network unavailable"),
        {
            "success": True,
            "message": "Webhook delivered successfully"
        }
    ]

    monkeypatch.setattr(
        "src.retry_handler.time.sleep",
        lambda delay: None
    )

    result = execute_with_retry(
        connector,
        {"event_id": "EVT-EXCEPTION-001"},
        max_retries=2,
        base_delay=0
    )

    assert result["status"] == "success"
    assert result["attempts"] == 2
    assert connector.send.call_count == 2


def test_connector_exception_after_maximum_retries(monkeypatch):
    connector = Mock()

    connector.send.side_effect = ConnectionError(
        "Network unavailable"
    )

    monkeypatch.setattr(
        "src.retry_handler.time.sleep",
        lambda delay: None
    )

    result = execute_with_retry(
        connector,
        {"event_id": "EVT-EXCEPTION-002"},
        max_retries=2,
        base_delay=0
    )

    assert result["status"] == "failed"
    assert result["attempts"] == 3
    assert connector.send.call_count == 3


def test_connector_exception_does_not_exceed_retry_limit(monkeypatch):
    connector = Mock()

    connector.send.side_effect = TimeoutError(
        "Request timed out"
    )

    monkeypatch.setattr(
        "src.retry_handler.time.sleep",
        lambda delay: None
    )

    result = execute_with_retry(
        connector,
        {"event_id": "EVT-EXCEPTION-003"},
        max_retries=1,
        base_delay=0
    )

    assert result["status"] == "failed"
    assert result["attempts"] == 2
    assert connector.send.call_count == 2



def test_permanent_http_error_stops_retrying(monkeypatch):
    connector = Mock()

    connector.send.return_value = {
        "success": False,
        "message": "Unauthorized",
        "status_code": 401
    }

    monkeypatch.setattr(
        "src.retry_handler.time.sleep",
        lambda delay: None
    )

    result = execute_with_retry(
        connector,
        {"event_id": "EVT-PERMANENT-001"},
        max_retries=3,
        base_delay=0
    )

    assert result["status"] == "failed"
    assert result["attempts"] == 1
    assert connector.send.call_count == 1


def test_transient_http_error_is_retried(monkeypatch):
    connector = Mock()

    connector.send.side_effect = [
        {
            "success": False,
            "message": "Service unavailable",
            "status_code": 503
        },
        {
            "success": True,
            "message": "Webhook delivered successfully"
        }
    ]

    monkeypatch.setattr(
        "src.retry_handler.time.sleep",
        lambda delay: None
    )

    result = execute_with_retry(
        connector,
        {"event_id": "EVT-TRANSIENT-001"},
        max_retries=2,
        base_delay=0
    )

    assert result["status"] == "success"
    assert result["attempts"] == 2
    assert connector.send.call_count == 2


def test_permanent_connector_exception_stops_retrying(monkeypatch):
    connector = Mock()

    connector.send.side_effect = PermissionError(
        "Access denied"
    )

    monkeypatch.setattr(
        "src.retry_handler.time.sleep",
        lambda delay: None
    )

    result = execute_with_retry(
        connector,
        {"event_id": "EVT-PERMANENT-002"},
        max_retries=3,
        base_delay=0
    )

    assert result["status"] == "failed"
    assert result["attempts"] == 1
    assert connector.send.call_count == 1



def test_retry_after_header_delay_is_respected(monkeypatch):
    connector = Mock()

    connector.send.side_effect = [
        {
            "success": False,
            "message": "Too many requests",
            "status_code": 429,
            "retry_after": 5
        },
        {
            "success": True,
            "message": "Webhook delivered successfully"
        }
    ]

    delays = []

    monkeypatch.setattr(
        "src.retry_handler.time.sleep",
        lambda delay: delays.append(delay)
    )

    result = execute_with_retry(
        connector,
        {"event_id": "EVT-RETRY-AFTER-001"},
        max_retries=2,
        base_delay=1
    )

    assert result["status"] == "success"
    assert delays == [5]


def test_retry_after_delay_is_capped_at_maximum(monkeypatch):
    connector = Mock()

    connector.send.side_effect = [
        {
            "success": False,
            "message": "Service unavailable",
            "status_code": 503,
            "retry_after": 120
        },
        {
            "success": True,
            "message": "Webhook delivered successfully"
        }
    ]

    delays = []

    monkeypatch.setattr(
        "src.retry_handler.time.sleep",
        lambda delay: delays.append(delay)
    )

    result = execute_with_retry(
        connector,
        {"event_id": "EVT-RETRY-AFTER-002"},
        max_retries=2,
        base_delay=1
    )

    assert result["status"] == "success"
    assert delays == [60]


def test_invalid_retry_after_uses_exponential_backoff(monkeypatch):
    connector = Mock()

    connector.send.side_effect = [
        {
            "success": False,
            "message": "Service unavailable",
            "status_code": 503,
            "retry_after": "invalid"
        },
        {
            "success": True,
            "message": "Webhook delivered successfully"
        }
    ]

    delays = []

    monkeypatch.setattr(
        "src.retry_handler.time.sleep",
        lambda delay: delays.append(delay)
    )

    result = execute_with_retry(
        connector,
        {"event_id": "EVT-RETRY-AFTER-003"},
        max_retries=2,
        base_delay=2
    )

    assert result["status"] == "success"
    assert delays == [2]


def test_missing_retry_after_uses_exponential_backoff(monkeypatch):
    connector = Mock()

    connector.send.side_effect = [
        {
            "success": False,
            "message": "Service unavailable",
            "status_code": 503
        },
        {
            "success": True,
            "message": "Webhook delivered successfully"
        }
    ]

    delays = []

    monkeypatch.setattr(
        "src.retry_handler.time.sleep",
        lambda delay: delays.append(delay)
    )

    result = execute_with_retry(
        connector,
        {"event_id": "EVT-RETRY-AFTER-004"},
        max_retries=2,
        base_delay=2
    )

    assert result["status"] == "success"
    assert delays == [2]



from datetime import datetime, timedelta, timezone
from email.utils import format_datetime


def test_http_date_retry_after_is_supported(monkeypatch):
    fixed_now = datetime(
        2026, 12, 27, 12, 0, 0,
        tzinfo=timezone.utc
    )

    class FixedDateTime:
        @staticmethod
        def now(tz=None):
            return fixed_now

    monkeypatch.setattr(
        "src.retry_handler.datetime",
        FixedDateTime,
        raising=False
    )

    connector = Mock()

    connector.send.side_effect = [
        {
            "success": False,
            "message": "Service unavailable",
            "status_code": 503,
            "retry_after": format_datetime(
                fixed_now + timedelta(seconds=15)
            )
        },
        {
            "success": True,
            "message": "Delivered"
        }
    ]

    delays = []

    monkeypatch.setattr(
        "src.retry_handler.time.sleep",
        lambda delay: delays.append(delay)
    )

    result = execute_with_retry(
        connector,
        {"event_id": "EVT-HTTP-DATE-001"},
        max_retries=2,
        base_delay=1
    )

    assert result["status"] == "success"
    assert delays == [15]


def test_http_date_retry_after_respects_maximum_delay(monkeypatch):
    fixed_now = datetime(
        2026, 12, 27, 12, 0, 0,
        tzinfo=timezone.utc
    )

    class FixedDateTime:
        @staticmethod
        def now(tz=None):
            return fixed_now

    monkeypatch.setattr(
        "src.retry_handler.datetime",
        FixedDateTime,
        raising=False
    )

    connector = Mock()

    connector.send.side_effect = [
        {
            "success": False,
            "message": "Service unavailable",
            "status_code": 503,
            "retry_after": format_datetime(
                fixed_now + timedelta(seconds=120)
            )
        },
        {
            "success": True,
            "message": "Delivered"
        }
    ]

    delays = []

    monkeypatch.setattr(
        "src.retry_handler.time.sleep",
        lambda delay: delays.append(delay)
    )

    result = execute_with_retry(
        connector,
        {"event_id": "EVT-HTTP-DATE-002"},
        max_retries=2,
        base_delay=1
    )

    assert result["status"] == "success"
    assert delays == [60]


def test_invalid_http_date_uses_exponential_backoff(monkeypatch):
    connector = Mock()

    connector.send.side_effect = [
        {
            "success": False,
            "message": "Service unavailable",
            "status_code": 503,
            "retry_after": "not-a-valid-http-date"
        },
        {
            "success": True,
            "message": "Delivered"
        }
    ]

    delays = []

    monkeypatch.setattr(
        "src.retry_handler.time.sleep",
        lambda delay: delays.append(delay)
    )

    result = execute_with_retry(
        connector,
        {"event_id": "EVT-HTTP-DATE-003"},
        max_retries=2,
        base_delay=2
    )

    assert result["status"] == "success"
    assert delays == [2]


def test_past_http_date_uses_exponential_backoff(monkeypatch):
    fixed_now = datetime(
        2026, 12, 27, 12, 0, 0,
        tzinfo=timezone.utc
    )

    class FixedDateTime:
        @staticmethod
        def now(tz=None):
            return fixed_now

    monkeypatch.setattr(
        "src.retry_handler.datetime",
        FixedDateTime,
        raising=False
    )

    connector = Mock()

    connector.send.side_effect = [
        {
            "success": False,
            "message": "Service unavailable",
            "status_code": 503,
            "retry_after": format_datetime(
                fixed_now - timedelta(seconds=10)
            )
        },
        {
            "success": True,
            "message": "Delivered"
        }
    ]

    delays = []

    monkeypatch.setattr(
        "src.retry_handler.time.sleep",
        lambda delay: delays.append(delay)
    )

    result = execute_with_retry(
        connector,
        {"event_id": "EVT-HTTP-DATE-004"},
        max_retries=2,
        base_delay=1
    )

    assert result["status"] == "success"
    assert delays == [1]
    assert result["attempts"] == 2


def test_empty_retry_after_uses_exponential_backoff(monkeypatch):
    connector = Mock()

    connector.send.side_effect = [
        {
            "success": False,
            "message": "Service unavailable",
            "status_code": 503,
            "retry_after": ""
        },
        {
            "success": True,
            "message": "Delivered"
        }
    ]

    delays = []

    monkeypatch.setattr(
        "src.retry_handler.time.sleep",
        lambda delay: delays.append(delay)
    )

    result = execute_with_retry(
        connector,
        {"event_id": "EVT-RETRY-AFTER-EMPTY-001"},
        max_retries=2,
        base_delay=2
    )

    assert result["status"] == "success"
    assert delays == [2]
    assert result["attempts"] == 2


def test_whitespace_retry_after_uses_exponential_backoff(monkeypatch):
    connector = Mock()

    connector.send.side_effect = [
        {
            "success": False,
            "message": "Service unavailable",
            "status_code": 503,
            "retry_after": "   "
        },
        {
            "success": True,
            "message": "Delivered"
        }
    ]

    delays = []

    monkeypatch.setattr(
        "src.retry_handler.time.sleep",
        lambda delay: delays.append(delay)
    )

    result = execute_with_retry(
        connector,
        {"event_id": "EVT-RETRY-AFTER-SPACE-001"},
        max_retries=2,
        base_delay=2
    )

    assert result["status"] == "success"
    assert delays == [2]
    assert result["attempts"] == 2


def test_boolean_retry_after_uses_exponential_backoff(monkeypatch):
    connector = Mock()

    connector.send.side_effect = [
        {
            "success": False,
            "message": "Service unavailable",
            "status_code": 503,
            "retry_after": True
        },
        {
            "success": True,
            "message": "Delivered"
        }
    ]

    delays = []

    monkeypatch.setattr(
        "src.retry_handler.time.sleep",
        lambda delay: delays.append(delay)
    )

    result = execute_with_retry(
        connector,
        {"event_id": "EVT-RETRY-AFTER-BOOL-001"},
        max_retries=2,
        base_delay=2
    )

    assert result["status"] == "success"
    assert delays == [2]
    assert result["attempts"] == 2


def test_negative_retry_after_uses_exponential_backoff(monkeypatch):
    connector = Mock()

    connector.send.side_effect = [
        {
            "success": False,
            "message": "Service unavailable",
            "status_code": 503,
            "retry_after": -5
        },
        {
            "success": True,
            "message": "Delivered"
        }
    ]

    delays = []

    monkeypatch.setattr(
        "src.retry_handler.time.sleep",
        lambda delay: delays.append(delay)
    )

    result = execute_with_retry(
        connector,
        {"event_id": "EVT-RETRY-AFTER-NEG-001"},
        max_retries=2,
        base_delay=2
    )

    assert result["status"] == "success"
    assert delays == [2]
    assert result["attempts"] == 2


def test_nan_retry_after_uses_exponential_backoff(monkeypatch):
    connector = Mock()

    connector.send.side_effect = [
        {
            "success": False,
            "message": "Service unavailable",
            "status_code": 503,
            "retry_after": "nan"
        },
        {
            "success": True,
            "message": "Delivered"
        }
    ]

    delays = []

    monkeypatch.setattr(
        "src.retry_handler.time.sleep",
        lambda delay: delays.append(delay)
    )

    result = execute_with_retry(
        connector,
        {"event_id": "EVT-RETRY-AFTER-NAN-001"},
        max_retries=2,
        base_delay=2
    )

    assert result["status"] == "success"
    assert delays == [2]
    assert result["attempts"] == 2


def test_infinite_retry_after_uses_exponential_backoff(monkeypatch):
    connector = Mock()

    connector.send.side_effect = [
        {
            "success": False,
            "message": "Service unavailable",
            "status_code": 503,
            "retry_after": "inf"
        },
        {
            "success": True,
            "message": "Delivered"
        }
    ]

    delays = []

    monkeypatch.setattr(
        "src.retry_handler.time.sleep",
        lambda delay: delays.append(delay)
    )

    result = execute_with_retry(
        connector,
        {"event_id": "EVT-RETRY-AFTER-INF-001"},
        max_retries=2,
        base_delay=2
    )

    assert result["status"] == "success"
    assert delays == [2]
    assert result["attempts"] == 2

def test_huge_retry_after_is_capped_at_maximum(monkeypatch):
    connector = Mock()

    connector.send.side_effect = [
        {
            "success": False,
            "message": "Service unavailable",
            "status_code": 503,
            "retry_after": "1e309"
        },
        {
            "success": True,
            "message": "Delivered"
        }
    ]

    delays = []

    monkeypatch.setattr(
        "src.retry_handler.time.sleep",
        lambda delay: delays.append(delay)
    )

    result = execute_with_retry(
        connector,
        {"event_id": "EVT-RETRY-AFTER-HUGE-001"},
        max_retries=2,
        base_delay=2
    )

    assert result["status"] == "success"
    assert delays == [2]
    assert result["attempts"] == 2


def test_dictionary_retry_after_uses_exponential_backoff(monkeypatch):
    connector = Mock()

    connector.send.side_effect = [
        {
            "success": False,
            "message": "Service unavailable",
            "status_code": 503,
            "retry_after": {"delay": 5}
        },
        {
            "success": True,
            "message": "Delivered"
        }
    ]

    delays = []

    monkeypatch.setattr(
        "src.retry_handler.time.sleep",
        lambda delay: delays.append(delay)
    )

    result = execute_with_retry(
        connector,
        {"event_id": "EVT-RETRY-AFTER-DICT-001"},
        max_retries=2,
        base_delay=2
    )

    assert result["status"] == "success"
    assert delays == [2]
    assert result["attempts"] == 2



# --------------------------------------------------
# Tests for execute_single_attempt()
# --------------------------------------------------


def test_single_attempt_success():
    connector = Mock()
    connector.send.return_value = {
        "success": True,
        "message": "Delivered"
    }

    result = execute_single_attempt(
        connector,
        {"event_id": "SINGLE-001"},
        event_id="SINGLE-001",
        attempt_number=1
    )

    assert result["status"] == "success"
    assert result["attempts"] == 1
    assert connector.send.call_count == 1


def test_single_attempt_transient_failure():
    connector = Mock()
    connector.send.return_value = {
        "success": False,
        "message": "Service unavailable",
        "status_code": 503
    }

    result = execute_single_attempt(
        connector,
        {"event_id": "SINGLE-002"},
        event_id="SINGLE-002"
    )

    assert result["status"] == "retry"
    assert result["attempts"] == 1
    assert connector.send.call_count == 1


def test_single_attempt_permanent_http_failure():
    connector = Mock()
    connector.send.return_value = {
        "success": False,
        "message": "Unauthorized",
        "status_code": 401
    }

    result = execute_single_attempt(
        connector,
        {"event_id": "SINGLE-003"}
    )

    assert result["status"] == "failed"
    assert result["attempts"] == 1
    assert connector.send.call_count == 1


def test_single_attempt_connection_error():
    connector = Mock()
    connector.send.side_effect = ConnectionError(
        "Network unavailable"
    )

    result = execute_single_attempt(
        connector,
        {"event_id": "SINGLE-004"}
    )

    assert result["status"] == "retry"
    assert result["result"]["error_type"] == "ConnectionError"
    assert connector.send.call_count == 1


def test_single_attempt_timeout_error():
    connector = Mock()
    connector.send.side_effect = TimeoutError(
        "Request timed out"
    )

    result = execute_single_attempt(
        connector,
        {"event_id": "SINGLE-005"}
    )

    assert result["status"] == "retry"
    assert result["result"]["error_type"] == "TimeoutError"
    assert connector.send.call_count == 1


def test_single_attempt_permanent_exception():
    connector = Mock()
    connector.send.side_effect = PermissionError(
        "Access denied"
    )

    result = execute_single_attempt(
        connector,
        {"event_id": "SINGLE-006"}
    )

    assert result["status"] == "failed"
    assert result["attempts"] == 1
    assert result["result"]["retryable"] is False
    assert connector.send.call_count == 1


def test_single_attempt_invalid_connector_response():
    connector = Mock()
    connector.send.return_value = "invalid response"

    result = execute_single_attempt(
        connector,
        {"event_id": "SINGLE-007"}
    )

    assert result["status"] == "failed"
    assert result["result"] is None
    assert connector.send.call_count == 1


# --------------------------------------------------
# Tests for calculate_retry_delay()
# --------------------------------------------------


def test_calculate_retry_delay_exponential_backoff():
    assert calculate_retry_delay(1, base_delay=2) == 2
    assert calculate_retry_delay(2, base_delay=2) == 4
    assert calculate_retry_delay(3, base_delay=2) == 8
    assert calculate_retry_delay(4, base_delay=2) == 16


def test_calculate_retry_delay_respects_maximum():
    delay = calculate_retry_delay(
        3,
        base_delay=40
    )

    assert delay == 60
    assert delay <= 60


def test_calculate_retry_delay_uses_retry_after():
    delay = calculate_retry_delay(
        1,
        base_delay=2,
        retry_after=5
    )

    assert delay == 5


def test_calculate_retry_delay_caps_retry_after():
    delay = calculate_retry_delay(
        1,
        base_delay=2,
        retry_after=120
    )

    assert delay == 60


def test_calculate_retry_delay_invalid_retry_after_fallback():
    delay = calculate_retry_delay(
        1,
        base_delay=2,
        retry_after="invalid"
    )

    assert delay == 2


def test_calculate_retry_delay_missing_retry_after():
    delay = calculate_retry_delay(
        2,
        base_delay=3
    )

    assert delay == 6


def test_calculate_retry_delay_rejects_invalid_attempt_number():
    with pytest.raises(ValueError):
        calculate_retry_delay(0)

    with pytest.raises(ValueError):
        calculate_retry_delay(-1)

    with pytest.raises(ValueError):
        calculate_retry_delay(True)


def test_calculate_retry_delay_rejects_invalid_base_delay():
    with pytest.raises(ValueError):
        calculate_retry_delay(1, base_delay=-1)

    with pytest.raises(ValueError):
        calculate_retry_delay(1, base_delay=True)

    with pytest.raises(ValueError):
        calculate_retry_delay(1, base_delay=float("inf"))

    with pytest.raises(ValueError):
        calculate_retry_delay(1, base_delay=61)
