from src.mock_connector import MockWebhookConnector
from src.retry_handler import execute_with_retry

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
