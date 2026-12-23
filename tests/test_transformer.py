from src.transformer import transform_webhook_payload


def test_transform_webhook_payload():
    payload = {
        "event_id": " EVT-001 ",
        "event_type": "order.created",
        "data": {
            "order_id": " ORD-101 ",
            "amount": 1500
        }
    }

    result = transform_webhook_payload(payload)

    assert result["event_id"] == "EVT-001"
    assert result["event_type"] == "order.created"
    assert result["order_id"] == "ORD-101"
    assert result["amount"] == 1500
    assert result["processing_status"] == "pending"


def test_original_payload_is_not_modified():
    payload = {
        "event_id": " EVT-001 ",
        "event_type": "order.created",
        "data": {
            "order_id": " ORD-101 ",
            "amount": 1500
        }
    }

    original_event_id = payload["event_id"]

    transform_webhook_payload(payload)

    assert payload["event_id"] == original_event_id
