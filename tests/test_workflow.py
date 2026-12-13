
from src.workflow import process_webhook, calculate_backoff


def sample_event(failures=0, event_id="EVT-001"):
    return {
        "event_id": event_id,
        "event_type": "order.created",
        "payload": {
            "order_id": 101,
            "amount": 500,
        },
        "failures_before_success": failures,
    }


def test_successful_delivery():
    result = process_webhook(
        sample_event(event_id="EVT-SUCCESS"),
        sleep_enabled=False,
    )

    assert result["status"] == "success"
    assert result["attempts"] == 1


def test_retry_then_success():
    result = process_webhook(
        sample_event(failures=2, event_id="EVT-RETRY"),
        sleep_enabled=False,
    )

    assert result["status"] == "success"
    assert result["attempts"] == 3


def test_maximum_retries_exhausted():
    result = process_webhook(
        sample_event(failures=5, event_id="EVT-FAILED"),
        sleep_enabled=False,
    )

    assert result["status"] == "failed"
    assert result["attempts"] == 4


def test_invalid_event():
    result = process_webhook(
        {"event_id": ""},
        sleep_enabled=False,
    )

    assert result["status"] == "rejected"
    assert result["attempts"] == 0


def test_exponential_backoff():
    assert calculate_backoff(1) == 1
    assert calculate_backoff(2) == 2
    assert calculate_backoff(3) == 4


def test_duplicate_event_rejected():
    event = sample_event(event_id="EVT-DUPLICATE")

    first = process_webhook(
        event,
        sleep_enabled=False,
    )

    second = process_webhook(
        event,
        sleep_enabled=False,
    )

    assert first["status"] == "success"
    assert second["status"] == "duplicate"
    assert second["attempts"] == 0
