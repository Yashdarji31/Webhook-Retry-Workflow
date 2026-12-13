
from typing import Any


class ValidationError(ValueError):
    """Raised when a webhook event is invalid."""


def validate_event(event: Any) -> dict:
    """Validate the incoming webhook event."""

    if not isinstance(event, dict):
        raise ValidationError("Event must be a JSON object.")

    required_fields = {"event_id", "event_type", "payload"}

    missing_fields = required_fields - event.keys()

    if missing_fields:
        raise ValidationError(
            f"Missing required fields: {', '.join(sorted(missing_fields))}"
        )

    event_id = event["event_id"]
    event_type = event["event_type"]
    payload = event["payload"]

    if not isinstance(event_id, str) or not event_id.strip():
        raise ValidationError("event_id must be a non-empty string.")

    if len(event_id) > 100:
        raise ValidationError("event_id cannot exceed 100 characters.")

    if not isinstance(event_type, str) or not event_type.strip():
        raise ValidationError("event_type must be a non-empty string.")

    if not isinstance(payload, dict):
        raise ValidationError("payload must be a JSON object.")

    failures = event.get("failures_before_success", 0)

    if type(failures) is not int or not 0 <= failures <= 5:
        raise ValidationError(
            "failures_before_success must be an integer between 0 and 5."
        )

    return {
        "event_id": event_id.strip(),
        "event_type": event_type.strip(),
        "payload": payload,
        "failures_before_success": failures,
    }
