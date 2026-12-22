def transform_webhook_payload(payload):
    """
    Transform a validated webhook payload
    into the internal processing format.
    """

    transformed_data = {
        "event_id": payload["event_id"].strip(),
        "event_type": payload["event_type"].strip(),
        "order_id": payload["data"]["order_id"].strip(),
        "amount": payload["data"]["amount"],
        "processing_status": "pending"
    }

    return transformed_data
