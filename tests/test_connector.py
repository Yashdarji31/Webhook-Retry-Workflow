from src.mock_connector import MockWebhookConnector

import pytest


def test_negative_failures_before_success():
    with pytest.raises(ValueError):
        MockWebhookConnector(failures_before_success=-1)


def test_boolean_failures_before_success():
    with pytest.raises(ValueError):
        MockWebhookConnector(failures_before_success=True)

def test_connector_success_without_failures():
    connector = MockWebhookConnector()

    result = connector.send({"event_id": "EVT-001"})

    assert result["success"] is True
    assert result["attempt"] == 1


def test_connector_fails_before_success():
    connector = MockWebhookConnector(
        failures_before_success=2
    )

    first_result = connector.send({"event_id": "EVT-001"})
    second_result = connector.send({"event_id": "EVT-001"})
    third_result = connector.send({"event_id": "EVT-001"})

    assert first_result["success"] is False
    assert second_result["success"] is False
    assert third_result["success"] is True
    assert third_result["attempt"] == 3



def test_connector_restores_initial_attempt_count():
    connector = MockWebhookConnector(
        failures_before_success=3,
        initial_attempt_count=2
    )

    result = connector.send({"event_id": "EVT-002"})

    assert result["success"] is False
    assert result["attempt"] == 3


def test_connector_succeeds_after_restored_attempt_count():
    connector = MockWebhookConnector(
        failures_before_success=2,
        initial_attempt_count=2
    )

    result = connector.send({"event_id": "EVT-003"})

    assert result["success"] is True
    assert result["attempt"] == 3


def test_negative_initial_attempt_count():
    with pytest.raises(ValueError):
        MockWebhookConnector(initial_attempt_count=-1)


def test_boolean_initial_attempt_count():
    with pytest.raises(ValueError):
        MockWebhookConnector(initial_attempt_count=True)


def test_non_integer_initial_attempt_count():
    with pytest.raises(ValueError):
        MockWebhookConnector(initial_attempt_count=1.5)
