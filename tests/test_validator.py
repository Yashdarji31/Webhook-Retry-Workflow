from src.validator import validate_webhook_payload


def test_valid_webhook_payload():
    payload = {
        "event_id": "EVT-001",
        "event_type": "order.created",
        "data": {
            "order_id": "ORD-101",
            "amount": 1500
        }
    }

    is_valid, error = validate_webhook_payload(payload)

    assert is_valid is True
    assert error is None


def test_missing_event_id():
    payload = {
        "event_type": "order.created",
        "data": {
            "order_id": "ORD-101",
            "amount": 1500
        }
    }

    is_valid, error = validate_webhook_payload(payload)

    assert is_valid is False
    assert error == "event_id must be a non-empty string"


def test_missing_event_type():
    payload = {
        "event_id": "EVT-001",
        "data": {
            "order_id": "ORD-101",
            "amount": 1500
        }
    }

    is_valid, error = validate_webhook_payload(payload)

    assert is_valid is False
    assert error == "event_type must be a non-empty string"


def test_unsupported_event_type():
    payload = {
        "event_id": "EVT-001",
        "event_type": "payment.failed",
        "data": {
            "order_id": "ORD-101",
            "amount": 1500
        }
    }

    is_valid, error = validate_webhook_payload(payload)

    assert is_valid is False
    assert error == "Unsupported event_type"


def test_empty_data():
    payload = {
        "event_id": "EVT-001",
        "event_type": "order.created",
        "data": {}
    }

    is_valid, error = validate_webhook_payload(payload)

    assert is_valid is False
    assert error == "data must be a non-empty JSON object"


def test_missing_order_id():
    payload = {
        "event_id": "EVT-001",
        "event_type": "order.created",
        "data": {
            "amount": 1500
        }
    }

    is_valid, error = validate_webhook_payload(payload)

    assert is_valid is False
    assert error == "order_id must be a non-empty string"


def test_negative_amount():
    payload = {
        "event_id": "EVT-001",
        "event_type": "order.created",
        "data": {
            "order_id": "ORD-101",
            "amount": -100
        }
    }

    is_valid, error = validate_webhook_payload(payload)

    assert is_valid is False
    assert error == "amount must be a positive number"


def test_boolean_amount():
    payload = {
        "event_id": "EVT-001",
        "event_type": "order.created",
        "data": {
            "order_id": "ORD-101",
            "amount": True
        }
    }

    is_valid, error = validate_webhook_payload(payload)

    assert is_valid is False
    assert error == "amount must be a positive number"
