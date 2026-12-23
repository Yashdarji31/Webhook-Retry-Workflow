from src.workflow import process_webhook


def test_process_valid_webhook():
    payload = {
        "event_id": "EVT-001",
        "event_type": "order.created",
        "data": {
            "order_id": "ORD-101",
            "amount": 1500
        }
    }

    result = process_webhook(payload)

    assert result["status"] == "success"
    assert result["data"]["event_id"] == "EVT-001"
    assert result["data"]["order_id"] == "ORD-101"


def test_process_invalid_webhook():
    payload = {
        "event_type": "order.created",
        "data": {
            "order_id": "ORD-101",
            "amount": 1500
        }
    }

    result = process_webhook(payload)

    assert result["status"] == "failed"
    assert result["data"] is None
    assert result["message"] == "event_id must be a non-empty string"



def test_workflow_delivery_success_after_retries():
    payload = {
        "event_id": "EVT-003",
        "event_type": "order.created",
        "data": {
            "order_id": "ORD-103",
            "amount": 2500
        }
    }

    result = process_webhook(
        payload,
        failures_before_success=2,
        max_retries=3,
        base_delay=0
    )

    assert result["status"] == "success"
    assert result["delivery"]["attempts"] == 3


def test_workflow_delivery_failure():
    payload = {
        "event_id": "EVT-004",
        "event_type": "order.created",
        "data": {
            "order_id": "ORD-104",
            "amount": 3000
        }
    }

    result = process_webhook(
        payload,
        failures_before_success=5,
        max_retries=3,
        base_delay=0
    )

    assert result["status"] == "failed"
    assert result["delivery"]["attempts"] == 4


def test_duplicate_webhook_event_rejected():
    payload = {
        "event_id": "EVT-DUPLICATE-001",
        "event_type": "order.created",
        "data": {
            "order_id": "ORD-201",
            "amount": 1500
        }
    }

    first_result = process_webhook(
        payload,
        base_delay=0
    )

    second_result = process_webhook(
        payload,
        base_delay=0
    )

    assert first_result["status"] == "success"
    assert second_result["status"] == "duplicate"
    assert second_result["data"] is None


def test_invalid_event_does_not_get_registered():
    payload = {
        "event_id": "EVT-INVALID-001",
        "event_type": "unsupported.event",
        "data": {
            "order_id": "ORD-202",
            "amount": 1500
        }
    }

    first_result = process_webhook(payload)
    second_result = process_webhook(payload)

    assert first_result["status"] == "failed"
    assert second_result["status"] == "failed"
    


def test_failed_delivery_does_not_mark_event_as_processed():
    payload = {
        "event_id": "EVT-RETRY-001",
        "event_type": "order.created",
        "data": {
            "order_id": "ORD-301",
            "amount": 2500
        }
    }

    first_result = process_webhook(
        payload,
        failures_before_success=5,
        max_retries=1,
        base_delay=0
    )

    second_result = process_webhook(
        payload,
        failures_before_success=0,
        base_delay=0
    )

    assert first_result["status"] == "failed"
    assert second_result["status"] == "success"


def test_successful_delivery_rejects_duplicate_event():
    payload = {
        "event_id": "EVT-DUPLICATE-002",
        "event_type": "order.created",
        "data": {
            "order_id": "ORD-302",
            "amount": 3500
        }
    }

    first_result = process_webhook(
        payload,
        base_delay=0
    )

    second_result = process_webhook(
        payload,
        base_delay=0
    )

    assert first_result["status"] == "success"
    assert second_result["status"] == "duplicate"
