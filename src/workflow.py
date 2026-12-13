
import time
from typing import Any

from src.validator import validate_event, ValidationError
from src.mock_connector import send_mock_webhook


MAX_RETRIES = 3
BASE_DELAY = 1

# Store successfully processed event IDs during application runtime.
processed_event_ids = set()


def calculate_backoff(attempt: int) -> int:
    """Calculate exponential backoff delay in seconds."""
    return BASE_DELAY * (2 ** (attempt - 1))


def process_webhook(
    event: Any,
    sleep_enabled: bool = True,
) -> dict:
    """Validate, transform, deliver and retry a webhook event."""

    logs = []

    # Step 1: Validate incoming event.
    try:
        validated_event = validate_event(event)

    except ValidationError as error:
        return {
            "status": "rejected",
            "event_id": None,
            "attempts": 0,
            "logs": [
                {
                    "step": "validation",
                    "message": str(error),
                }
            ],
        }

    event_id = validated_event["event_id"]

    logs.append({
        "step": "validation",
        "message": "Event validated successfully.",
    })

    # Step 2: Check for duplicate events.
    if event_id in processed_event_ids:
        return {
            "status": "duplicate",
            "event_id": event_id,
            "attempts": 0,
            "logs": [
                {
                    "step": "duplicate_check",
                    "message": "This event has already been processed.",
                }
            ],
        }

    logs.append({
        "step": "duplicate_check",
        "message": "No duplicate event detected.",
    })

    # Step 3: Transform payload.
    transformed_event = {
        **validated_event,
        "payload": {
            **validated_event["payload"],
            "processed": True,
        },
    }

    logs.append({
        "step": "transformation",
        "message": "Payload transformed successfully.",
    })

    # Step 4: Attempt mock webhook delivery.
    total_attempts = MAX_RETRIES + 1

    for attempt in range(1, total_attempts + 1):

        result = send_mock_webhook(transformed_event, attempt)

        logs.append({
            "step": "delivery",
            "attempt": attempt,
            "status_code": result["status_code"],
            "message": result["message"],
        })

        # Step 5: Handle successful delivery.
        if result["success"]:

            # Record event ID only after successful delivery.
            processed_event_ids.add(event_id)

            logs.append({
                "step": "completed",
                "message": "Webhook delivery successful.",
            })

            return {
                "status": "success",
                "event_id": event_id,
                "attempts": attempt,
                "result": result,
                "logs": logs,
            }

        # Step 6: Schedule bounded exponential backoff.
        if attempt < total_attempts:

            delay = calculate_backoff(attempt)

            logs.append({
                "step": "retry",
                "attempt": attempt,
                "delay_seconds": delay,
                "message": f"Retry scheduled after {delay} seconds.",
            })

            if sleep_enabled:
                time.sleep(delay)

    # Step 7: Maximum retries exhausted.
    logs.append({
        "step": "failed",
        "message": "Maximum retry attempts exhausted.",
    })

    return {
        "status": "failed",
        "event_id": event_id,
        "attempts": total_attempts,
        "result": result,
        "logs": logs,
    }
