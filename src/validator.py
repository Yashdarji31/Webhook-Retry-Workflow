def validate_webhook_payload(payload):
    """
    Validate an incoming webhook payload.

    Returns:
        tuple: (is_valid, error_message)
    """

    # Check payload type
    if not isinstance(payload, dict):
        return False, "Payload must be a JSON object"

    # Validate event_id
    event_id = payload.get("event_id")

    if not isinstance(event_id, str) or not event_id.strip():
        return False, "event_id must be a non-empty string"

    # Validate event_type
    event_type = payload.get("event_type")

    if not isinstance(event_type, str) or not event_type.strip():
        return False, "event_type must be a non-empty string"

    if event_type != "order.created":
        return False, "Unsupported event_type"

    # Validate data
    data = payload.get("data")

    if not isinstance(data, dict) or not data:
        return False, "data must be a non-empty JSON object"

    # Validate order_id
    order_id = data.get("order_id")

    if not isinstance(order_id, str) or not order_id.strip():
        return False, "order_id must be a non-empty string"

    # Validate amount
    amount = data.get("amount")

    if (
        isinstance(amount, bool)
        or not isinstance(amount, (int, float))
        or amount <= 0
    ):
        return False, "amount must be a positive number"

    return True, None
